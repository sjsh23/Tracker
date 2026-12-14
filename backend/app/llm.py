"""The LLM step: masked text in, draft transactions out.

The provider sits behind one small interface (`DraftProvider`) so Groq can be
swapped (docs/prd.md risks). It only ever receives masked text. Any failure
(timeout, network error, HTTP 429 or 5xx, output that does not fit the contract)
raises `LlmUnavailable`; the pipeline then leaves the message `pending` for the
sweeper. Logs carry exception class names only, never message text.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import get_settings
from app.masking import parse_idr, unmask
from app.timeutil import WIB

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Worst case about 8 s: connect 2 + write 1 + read 5. The sweep budget rule uses this.
GROQ_TIMEOUT_S = 8
_TIMEOUT = httpx.Timeout(connect=2.0, write=1.0, read=5.0, pool=1.0)
MAX_ITEMS = 10
MERCHANT_MAX = 200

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


class GroqProvider:
    provider = "groq"

    def __init__(self, api_key: str, model: str, transport: httpx.BaseTransport | None = None):
        self.model = model
        self._client = httpx.Client(
            timeout=_TIMEOUT,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    def complete(self, masked_text: str) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": masked_text},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 600,
        }
        try:
            response = self._client.post(GROQ_URL, json=payload)
        except httpx.HTTPError as exc:
            raise LlmUnavailable(type(exc).__name__) from None
        if response.status_code != 200:
            raise LlmUnavailable(f"http_{response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
            result = json.loads(content)
        except (ValueError, KeyError, IndexError, TypeError):
            raise LlmUnavailable("bad_json") from None
        if not isinstance(result, dict):
            raise LlmUnavailable("bad_json")
        return result


@lru_cache
def _groq() -> GroqProvider:
    settings = get_settings()
    assert settings.groq_api_key and settings.groq_model  # checked in Settings
    return GroqProvider(settings.groq_api_key.get_secret_value(), settings.groq_model)


def get_provider() -> DraftProvider | None:
    """FastAPI dependency: the LLM provider, or None when LLM_ENABLED=false."""
    return _groq() if get_settings().llm_enabled else None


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
