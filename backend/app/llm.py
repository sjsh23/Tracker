"""The LLM step: masked text in, draft transactions out.

Any OpenAI-compatible chat completions API works, set by LLM_BASE_URL, LLM_API_KEY
and LLM_MODEL (now Cloudflare Workers AI). The provider sits behind one small
interface (`DraftProvider`), so it can be swapped (docs/prd.md risks). It only
ever receives masked text. Any failure (timeout, network error, HTTP 429 such as
Cloudflare's daily limit, 5xx, output that does not fit the contract) raises
`LlmUnavailable`; the pipeline then leaves the message `pending` for the sweeper.
Logs carry reasons and exception class names only, never message text.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import get_settings
from app.masking import parse_idr, unmask
from app.timeutil import WIB

# Worst case about 8 s: connect 2 + write 1 + read 5. The sweep budget rule uses this.
LLM_TIMEOUT_S = 8
_TIMEOUT = httpx.Timeout(connect=2.0, write=1.0, read=5.0, pool=1.0)
MAX_ITEMS = 10
MERCHANT_MAX = 200
# Cloudflare Workers AI error code for "daily free allocation used up" (HTTP 429).
CLOUDFLARE_DAILY_LIMIT = 3036

SYSTEM_PROMPT = """\
You read one Indonesian bank or e-wallet notification and extract the money movements in it.
Sensitive values were replaced by placeholders such as [AMOUNT_1], [BALANCE_1], [ACCOUNT_1],
[CARD_1], [NAME_1], [PHONE_1], [EMAIL_1] and [REF_1]. Never guess what they hide.

Reply with JSON only, in exactly this shape:
{"transactions": [{"amount": "[AMOUNT_n]", "direction": "debit", "merchant": "text or null",
"occurred_at": "YYYY-MM-DDTHH:MM or YYYY-MM-DD or null"}]}

Rules:
- amount is exactly one [AMOUNT_n] placeholder that appears in the text. Never a [BALANCE_n].
- direction is "debit" when money leaves the account (payment, purchase, transfer out,
  top-up paid from it) and "credit" when money comes in (refund, incoming transfer, cashback).
- merchant is the shop, service or counterparty as written (it may be a placeholder such
  as [NAME_1]), or null.
- occurred_at is the transaction date and time as written in the text, or null.
- If the text holds no completed transaction (a promotion, a one-time code, a failed
  payment), reply {"transactions": []}.
"""


class LlmUnavailable(Exception):
    """The LLM gave nothing usable this time. The message stays pending for a retry."""

    def __init__(self, reason: str, response_json: dict[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        # What the model answered, if it answered: logged in llm_requests for the audit.
        self.response_json = response_json


class DraftProvider(Protocol):
    provider: str
    model: str

    def complete(self, masked_text: str) -> dict[str, Any]:
        """Send masked text, return the model's JSON object. Raise LlmUnavailable on failure."""
        ...


_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def provider_name(base_url: str) -> str:
    """The `llm_requests.provider` value, from the API host."""
    host = (urlsplit(base_url).hostname or base_url).lower()
    return "cloudflare" if host == "api.cloudflare.com" else host


class OpenAICompatibleProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        json_mode: str = "json_object",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider = provider_name(base_url)
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._json_mode = json_mode
        self._client = httpx.Client(
            timeout=_TIMEOUT,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    def complete(self, masked_text: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": masked_text},
            ],
            "temperature": 0,
            "max_tokens": 600,
        }
        if self._json_mode == "json_object":
            payload["response_format"] = {"type": "json_object"}
        try:
            response = self._client.post(self._url, json=payload)
        except httpx.HTTPError as exc:
            raise LlmUnavailable(type(exc).__name__) from None
        if response.status_code != 200:
            raise LlmUnavailable(_error_reason(response))
        try:
            body = response.json()
            if body.get("success") is False:
                raise LlmUnavailable("bad_json")
            content = body["choices"][0]["message"]["content"]
            result = content if isinstance(content, dict) else _json_from_text(content)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise LlmUnavailable("bad_json") from None
        if not isinstance(result, dict):
            raise LlmUnavailable("bad_json")
        return result


def _json_from_text(content: str) -> Any:
    """Parse the model's text as JSON, allowing a ```json fence around it (prompt-only mode)."""
    fenced = _FENCE.match(content)
    return json.loads(fenced.group(1) if fenced else content)


def _error_reason(response: httpx.Response) -> str:
    """Log reason for a non-200 answer. Cloudflare's daily limit gets its own name."""
    if response.status_code == 429:
        try:
            errors = response.json().get("errors") or []
            codes = {e.get("code") for e in errors if isinstance(e, dict)}
        except (ValueError, AttributeError):
            codes = set()
        if CLOUDFLARE_DAILY_LIMIT in codes:
            return "daily_limit"
    return f"http_{response.status_code}"


@lru_cache
def _provider() -> OpenAICompatibleProvider:
    settings = get_settings()
    # All three are required when LLM_ENABLED=true (checked in Settings).
    assert settings.llm_base_url and settings.llm_api_key and settings.llm_model
    return OpenAICompatibleProvider(
        settings.llm_base_url,
        settings.llm_api_key.get_secret_value(),
        settings.llm_model,
        settings.llm_json_mode,
    )


def get_provider() -> DraftProvider | None:
    """FastAPI dependency: the LLM provider, or None when LLM_ENABLED=false."""
    return _provider() if get_settings().llm_enabled else None


# ---------------------------------------------------------------------------
# Output contract
# ---------------------------------------------------------------------------


class _Item(BaseModel):
    model_config = ConfigDict(extra="ignore")
    amount: str
    direction: Literal["debit", "credit"]
    merchant: str | None = None
    occurred_at: str | None = None


class _Output(BaseModel):
    model_config = ConfigDict(extra="ignore")
    transactions: list[_Item] = Field(max_length=MAX_ITEMS)


@dataclass(frozen=True)
class Draft:
    amount_idr: int
    direction: str
    merchant: str | None
    occurred_at: datetime


_AMOUNT_PLACEHOLDER = re.compile(r"\[AMOUNT_\d+\]")


def to_drafts(
    output: dict[str, Any], mapping: dict[str, str], received_at: datetime
) -> list[Draft]:
    """Check the model's JSON against the contract and swap real values back in.

    An empty list is a valid answer ("no transaction here"). Anything that breaks
    the contract raises LlmUnavailable.
    """
    try:
        parsed = _Output.model_validate(output)
    except ValidationError:
        raise LlmUnavailable("bad_schema", output) from None
    drafts = []
    for item in parsed.transactions:
        amount_ph = item.amount.strip()
        if not _AMOUNT_PLACEHOLDER.fullmatch(amount_ph) or amount_ph not in mapping:
            raise LlmUnavailable("bad_amount", output)
        try:
            amount = parse_idr(mapping[amount_ph])
        except ValueError:
            raise LlmUnavailable("bad_amount", output) from None
        if amount <= 0:
            raise LlmUnavailable("bad_amount", output)
        merchant = None
        if item.merchant and item.merchant.strip() and item.merchant.strip().lower() != "null":
            try:
                merchant = unmask(item.merchant.strip(), mapping)[:MERCHANT_MAX]
            except KeyError:
                raise LlmUnavailable("unknown_placeholder", output) from None
        drafts.append(
            Draft(
                amount_idr=amount,
                direction=item.direction,
                merchant=merchant,
                occurred_at=_occurred_at(item.occurred_at, received_at),
            )
        )
    return drafts


def _occurred_at(value: str | None, received_at: datetime) -> datetime:
    """Read the model's date as Jakarta time; fall back to when the message arrived."""
    received = received_at.astimezone(WIB)
    if not value:
        return received
    text = value.strip()
    try:
        if len(text) == 10:
            day = date.fromisoformat(text)
            result = received if day == received.date() else datetime.combine(day, time(), WIB)
        else:
            result = datetime.fromisoformat(text)
            result = result.replace(tzinfo=WIB) if result.tzinfo is None else result
    except ValueError:
        return received
    # A date far from the arrival time is more likely a misread than the truth.
    if not (received - timedelta(days=31) <= result <= received + timedelta(days=1)):
        return received
    return result.astimezone(WIB)
