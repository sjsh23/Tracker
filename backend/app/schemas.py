"""Request models and response shapes shared by the app endpoints (docs/api.md).

Responses are plain dicts built here, so every endpoint shows a transaction,
account or category the same way. Timestamps are ISO 8601 in +07:00.
"""

import base64
import binascii
import json
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.errors import ApiError
from app.timeutil import iso_wib

Row = dict[str, Any]
SOURCE_LABELS = {"regex": "Auto", "llm": "LLM", "manual": "Manual"}

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


# --- small objects ----------------------------------------------------------


def account_ref(row: Row, prefix: str = "account_") -> dict[str, Any] | None:
    if row.get(f"{prefix}id") is None:
        return None
    return {
        "id": str(row[f"{prefix}id"]),
        "name": row[f"{prefix}name"],
        "type": row[f"{prefix}type"],
    }


def category_ref(row: Row, prefix: str = "category_") -> dict[str, Any] | None:
    if row.get(f"{prefix}id") is None:
        return None
    return {"id": str(row[f"{prefix}id"]), "name": row[f"{prefix}name"]}


def _id(value: Any) -> str | None:
    return str(value) if value is not None else None


def transaction_obj(row: Row) -> dict[str, Any]:
    """The transaction object of docs/api.md section 5."""
    return {
        "id": str(row["id"]),
        "amount_idr": row["amount_idr"],
        "direction": row["direction"],
        "merchant": row["merchant"],
        "occurred_at": iso_wib(row["occurred_at"]),
        "account": account_ref(row),
        "category": category_ref(row),
        "status": row["status"],
        "source": row["source"],
        "is_transfer": row["is_transfer"],
        "transfer_peer_id": _id(row["transfer_peer_id"]),
        "transfer_fee_for_id": _id(row["transfer_fee_for_id"]),
        "note": row["note"],
        "raw_message_id": _id(row["raw_message_id"]),
        "created_at": iso_wib(row["created_at"]),
        "updated_at": iso_wib(row["updated_at"]),
    }


def list_item(row: Row) -> dict[str, Any]:
    """An item of GET /transactions: a transaction, or a linked transfer pair as one row."""
    if row["is_transfer"] and row.get("peer_id") is not None:
        return {
            "kind": "transfer",
            "id": str(row["id"]),
            "debit_id": str(row["id"]),
            "credit_id": str(row["peer_id"]),
            "from_account": account_ref(row),
            "to_account": account_ref(row, "peer_account_"),
            "amount_idr": row["peer_amount_idr"],
            "fee_idr": row["fee_idr"] or 0,
            "occurred_at": iso_wib(row["occurred_at"]),
        }
    return {"kind": "transaction", **transaction_obj(row)}


def rule_obj(row: Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "pattern": row["pattern"],
        "category": {"id": str(row["category_id"]), "name": row["category_name"]},
    }


# --- cursor -----------------------------------------------------------------


def encode_cursor(occurred_at: datetime, row_id: UUID) -> str:
    raw = json.dumps({"o": occurred_at.isoformat(), "i": str(row_id)}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    """Opaque to the client; a cursor that was not ours gives 400."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        occurred_at = datetime.fromisoformat(data["o"])
        if occurred_at.tzinfo is None:
            raise ValueError
        return occurred_at, UUID(data["i"])
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise ApiError(400, "bad_request", "Invalid cursor") from None


# --- requests ---------------------------------------------------------------


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TransactionCreate(_In):
    amount_idr: int = Field(gt=0)
    direction: Literal["debit", "credit"]
    account_id: UUID
    merchant: str | None = Field(default=None, max_length=200)
    category_id: UUID | None = None
    occurred_at: AwareDatetime | None = None
    note: str | None = Field(default=None, max_length=1000)
    save_rule: bool = False


class TransactionPatch(_In):
    amount_idr: int | None = Field(default=None, gt=0)
    direction: Literal["debit", "credit"] | None = None
    account_id: UUID | None = None
    merchant: str | None = Field(default=None, max_length=200)
    category_id: UUID | None = None
    occurred_at: AwareDatetime | None = None
    note: str | None = Field(default=None, max_length=1000)
    save_rule: bool = False


class ConfirmEntry(_In):
    id: UUID | None = None
    amount_idr: int = Field(gt=0)
    direction: Literal["debit", "credit"]
    account_id: UUID
    merchant: str | None = Field(default=None, max_length=200)
    category_id: UUID | None = None
    occurred_at: AwareDatetime | None = None
    note: str | None = Field(default=None, max_length=1000)


class ConfirmIn(_In):
    transactions: list[ConfirmEntry] = Field(min_length=1, max_length=20)
    save_rule: bool = False


def clean_text(value: str | None) -> str | None:
    """Trim; an empty string means no value."""
    if value is None:
        return None
    value = value.strip()
    return value or None
