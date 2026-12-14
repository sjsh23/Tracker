"""POST /ingest: receipts from the iOS Shortcuts (docs/api.md section 4).

Checks run in this order, all before the database is touched: rate limit, size,
token, then JSON and validation. Limits come before the token, so someone
guessing tokens is slowed down too.
"""

import hmac
import json
import logging
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_core.core_schema import ValidationInfo

from app import repo
from app.config import get_settings
from app.db import get_conn
from app.errors import ApiError
from app.llm import DraftProvider, get_provider
from app.pipeline import Outcome, ingest_message, sweep_stale
from app.ratelimit import ingest_limiter
from app.timeutil import iso_wib

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 65_536
# The whole request, sweep included, aims to finish within this many seconds.
REQUEST_BUDGET_S = 20
STATUS_CODES = {"parsed": 201, "review": 201, "llm": 201, "failed": 202, "pending": 202}


class IngestIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source: Literal["email", "sms", "screenshot", "manual"]
    sender: str | None = Field(default=None, max_length=320, validate_default=True)
    subject: str | None = Field(default=None, max_length=2000)
    body: str
    received_at: AwareDatetime | None = None

    @field_validator("sender")
    @classmethod
    def sender_for_email_and_sms(cls, value: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("source") in ("email", "sms") and not (value and value.strip()):
            raise ValueError("required for email and sms")
        return value

    @field_validator("body")
    @classmethod
    def body_not_blank(cls, value: str) -> str:
        # Checked, never changed: the replay check compares bodies byte for byte.
        if not value.strip():
            raise ValueError("must not be empty")
        return value


async def ingest_guard(request: Request) -> tuple[IngestIn, float]:
    """Rate limit, size, token and validation, in that order. No database access."""
    started = time.monotonic()
    retry_after = ingest_limiter.hit()
    if retry_after is not None:
        raise ApiError(
            429,
            "rate_limited",
            "Too many requests, try again later",
            headers={"Retry-After": str(retry_after)},
        )
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "Body is over 64 KB")
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "Body is over 64 KB")
    token = request.headers.get("x-ingest-token", "").encode()
    expected = get_settings().ingest_token.get_secret_value().encode()
    if not hmac.compare_digest(token, expected):
        raise ApiError(401, "unauthorized", "Missing or wrong X-Ingest-Token")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ApiError(400, "bad_request", "Malformed JSON") from None
    try:
        return IngestIn.model_validate(data), started
    except ValidationError as exc:
        # Same location shape FastAPI gives body errors: ("body", <field>).
        errors = [{**err, "loc": ("body", *err["loc"])} for err in exc.errors()]
        raise RequestValidationError(errors) from None


@router.post("/ingest")
def ingest(
    guarded: Annotated[tuple[IngestIn, float], Depends(ingest_guard)],
    provider: Annotated[DraftProvider | None, Depends(get_provider)],
    conn: Annotated[repo.Conn, Depends(get_conn)],
) -> JSONResponse:
    message, started = guarded
    outcome = ingest_message(
        conn,
        source=message.source,
        sender=message.sender,
        subject=message.subject,
        body=message.body,
        received_at=message.received_at,
        provider=provider,
    )
    # Only now, with the new message done: retry one stale message if time allows.
    try:
        sweep_stale(conn, max_rows=1, deadline=started + REQUEST_BUDGET_S, provider=provider)
    except Exception as exc:  # the sweep must never fail the receipt's request
        logger.warning("Sweep after ingest failed: %s", type(exc).__name__)
    status_code = 200 if outcome.replay else STATUS_CODES.get(outcome.status, 202)
    return JSONResponse(ingest_body(outcome), status_code=status_code)


def ingest_body(outcome: Outcome) -> dict:
    return {
        "raw_message_id": str(outcome.raw_message_id),
        "status": outcome.status,
        "replay": outcome.replay,
        "transactions": [
            {
                "id": str(tx["id"]),
                "amount_idr": tx["amount_idr"],
                "direction": tx["direction"],
                "merchant": tx["merchant"],
                "occurred_at": iso_wib(tx["occurred_at"]),
                "status": tx["status"],
            }
            for tx in outcome.transactions
        ],
    }
