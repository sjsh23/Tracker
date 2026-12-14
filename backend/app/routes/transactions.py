"""Transactions (docs/api.md section 5): list, get, create, update, delete.

Only confirmed rows appear here; drafts live in the review queue and answer 404.
Marking and undoing transfers comes in step 7.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app import repo
from app.auth import require_owner
from app.db import get_conn
from app.errors import ApiError
from app.queries import transactions as tq
from app.schemas import (
    MONTH_PATTERN,
    TransactionCreate,
    TransactionPatch,
    clean_text,
    decode_cursor,
    encode_cursor,
    list_item,
    rule_obj,
    transaction_obj,
)
from app.timeutil import month_range, now_wib, parse_month

router = APIRouter(dependencies=[Depends(require_owner)])
Conn = Annotated[repo.Conn, Depends(get_conn)]


def list_transactions(
    conn: repo.Conn,
    *,
    month: str | None,
    account_id: UUID | None = None,
    category_id: UUID | None = None,
    q: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    """Shared by GET /transactions and the dashboard's `recent`."""
    start, end = month_range(parse_month(month))
    after = decode_cursor(cursor) if cursor else None
    filters = {"account_id": account_id, "category_id": category_id, "q": q}
    rows, more = tq.list_page(conn, start=start, end=end, after=after, limit=limit, **filters)
    dates = sorted({row["occurred_at"].astimezone(start.tzinfo).date() for row in rows})
    totals = tq.day_totals(conn, dates, start=start, end=end, **filters)
    return {
        "items": [list_item(row) for row in rows],
        "day_totals": [
            {
                "date": row["date"].isoformat(),
                "spent_idr": row["spent_idr"],
                "income_idr": row["income_idr"],
            }
            for row in totals
        ],
        "next_cursor": (
            encode_cursor(rows[-1]["occurred_at"], rows[-1]["id"]) if more and rows else None
        ),
    }


@router.get("/transactions")
def get_transactions(
    conn: Conn,
    month: Annotated[str | None, Query(pattern=MONTH_PATTERN)] = None,
    account_id: UUID | None = None,
    category_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
) -> dict[str, Any]:
    return list_transactions(
        conn,
        month=month,
        account_id=account_id,
        category_id=category_id,
        q=q,
        limit=limit,
        cursor=cursor,
    )


def _detail(conn: repo.Conn, tx: dict[str, Any]) -> dict[str, Any]:
    peer = tq.get(conn, tx["transfer_peer_id"]) if tx["transfer_peer_id"] else None
    fee = tq.fee_for(conn, tx) if tx["is_transfer"] else None
    return {
        **transaction_obj(tx),
        "transfer_peer": transaction_obj(peer) if peer else None,
        "fee": transaction_obj(fee) if fee else None,
    }


def _found(conn: repo.Conn, tx_id: UUID) -> dict[str, Any]:
    tx = tq.get(conn, tx_id)
    if tx is None:
        raise ApiError(404, "not_found", "No such transaction")
    return tx


def check_refs(conn: repo.Conn, account_id: UUID | None, category_id: UUID | None) -> None:
    if account_id is not None and not tq.account_exists(conn, account_id):
        raise ApiError(404, "not_found", "No such account")
    if category_id is not None and not tq.category_exists(conn, category_id):
        raise ApiError(404, "not_found", "No such category")


@router.get("/transactions/{tx_id}")
def get_transaction(conn: Conn, tx_id: UUID) -> dict[str, Any]:
    return _detail(conn, _found(conn, tx_id))


@router.post("/transactions", status_code=201)
def create_transaction(conn: Conn, body: TransactionCreate) -> dict[str, Any]:
    merchant, note = clean_text(body.merchant), clean_text(body.note)
    check_refs(conn, body.account_id, body.category_id)
    category_id = body.category_id
    if "category_id" not in body.model_fields_set and merchant:
        category_id = repo.category_for_merchant(conn, merchant)
    rule = None
    with conn.transaction():
        tx_id = tq.insert(
            conn,
            account_id=body.account_id,
            category_id=category_id,
            amount_idr=body.amount_idr,
            direction=body.direction,
            merchant=merchant,
            occurred_at=body.occurred_at or now_wib(),
            note=note,
            source="manual",
        )
        if body.save_rule and merchant and category_id:
            rule = tq.save_rule(conn, merchant, category_id, "manual")
    tx = tq.get(conn, tx_id)
    assert tx is not None
    return {"transaction": transaction_obj(tx), "rule_saved": rule_obj(rule) if rule else None}


@router.patch("/transactions/{tx_id}")
def update_transaction(conn: Conn, tx_id: UUID, body: TransactionPatch) -> dict[str, Any]:
    fields = body.model_fields_set - {"save_rule"}
    changes = {name: getattr(body, name) for name in fields}
    for required in ("amount_idr", "direction", "account_id", "occurred_at"):
        if required in changes and changes[required] is None:
            raise ApiError(422, "validation_error", f"{required} cannot be null")
    for name in ("merchant", "note"):
        if name in changes:
            changes[name] = clean_text(changes[name])
    with conn.transaction():
        tx = _found(conn, tx_id)
        linked = tx["is_transfer"] and tx["transfer_peer_id"] is not None
        if linked and {"amount_idr", "direction", "account_id"} & changes.keys():
            raise ApiError(409, "in_transfer", "Unlink the transfer first")
        check_refs(conn, changes.get("account_id"), changes.get("category_id"))
        tq.update(conn, tx_id, changes)
        rule = None
        merchant = changes.get("merchant", tx["merchant"])
        category_id = changes.get("category_id", tx["category_id"])
        if body.save_rule and merchant and category_id:
            rule = tq.save_rule(conn, merchant, category_id, "edit")
    updated = tq.get(conn, tx_id)
    assert updated is not None
    return {"transaction": transaction_obj(updated), "rule_saved": rule_obj(rule) if rule else None}


@router.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(conn: Conn, tx_id: UUID) -> Response:
    with conn.transaction():
        tx = _found(conn, tx_id)
        if tx["is_transfer"]:
            tq.undo_transfer(conn, tx)
        tq.delete(conn, tx_id)
    return Response(status_code=204)
