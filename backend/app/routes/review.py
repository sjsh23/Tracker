"""The review queue (docs/api.md section 7) and POST /sweep.

Every action locks the message first, so two taps (or two devices) can't both
resolve it: the second gets 409.
"""

import re
import time
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends

from app import repo
from app.auth import require_owner
from app.db import get_conn
from app.errors import ApiError
from app.llm import DraftProvider, get_provider
from app.pipeline import sweep_stale
from app.queries import review as rq
from app.queries import transactions as tq
from app.queries.dashboard import review_counts
from app.routes.transactions import check_refs
from app.schemas import (
    ConfirmIn,
    account_ref,
    category_ref,
    clean_text,
    rule_obj,
    transaction_obj,
)
from app.senders import best_match
from app.timeutil import iso_wib

router = APIRouter(dependencies=[Depends(require_owner)])
Conn = Annotated[repo.Conn, Depends(get_conn)]

KINDS = {"llm": "llm_draft", "review": "possible_duplicate", "failed": "failed"}
_PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")
SWEEP_ROWS = 3
SWEEP_BUDGET_S = 30


def _draft(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "amount_idr": row["amount_idr"],
        "direction": row["direction"],
        "merchant": row["merchant"],
        "category": category_ref(row),
        "account": account_ref(row),
        "occurred_at": iso_wib(row["occurred_at"]),
        "status": row["status"],
        "source": row["source"],
    }


def duplicate_of(
    conn: repo.Conn, raw: dict[str, Any], drafts: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Worked out on read, with the same rule as /ingest (docs/api.md section 4, step 4)."""
    for draft in drafts:
        dup_id = repo.find_duplicate(
            conn,
            raw_id=raw["id"],
            amount_idr=draft["amount_idr"],
            occurred_at=draft["occurred_at"],
            account_id=draft["account_id"],
            sender=raw["sender"],
            body=raw["body"],
        )
        if dup_id is None:
            continue
        dup = rq.duplicate_detail(conn, dup_id)
        if dup is None:
            continue
        if dup["raw_received_at"] is not None:
            gap = dup["raw_received_at"] - raw["received_at"]
        else:
            gap = dup["occurred_at"] - draft["occurred_at"]
        return {
            "transaction": {
                "id": str(dup["id"]),
                "amount_idr": dup["amount_idr"],
                "merchant": dup["merchant"],
                "occurred_at": iso_wib(dup["occurred_at"]),
            },
            "source": dup["raw_source"] or "manual",
            "same_sender": bool(raw["sender"]) and dup["raw_sender"] == raw["sender"],
            "seconds_apart": int(abs(gap.total_seconds())),
        }
    return None


def failure_reason(raw: dict[str, Any], llm: dict[str, Any] | None) -> str:
    if llm is not None and llm["mask_check"] == "blocked":
        return "mask_blocked"
    if raw["parse_attempts"] >= 3:
        return "retries_exhausted"
    if llm is not None:
        return "llm_failed"
    return "not_parsed"


@router.get("/review")
def get_review(conn: Conn) -> dict[str, Any]:
    items = rq.queue(conn)
    ids = [item["id"] for item in items]
    drafts = rq.drafts(conn, ids) if ids else {}
    llm_rows = rq.latest_llm_requests(conn, ids) if ids else {}
    accounts = repo.accounts_with_sender(conn)
    out = []
    for raw in items:
        account = best_match(raw["sender"], ((a, a["sender_match"]) for a in accounts))
        llm = llm_rows.get(raw["id"])
        failed = raw["parse_status"] == "failed"
        out.append(
            {
                "id": str(raw["id"]),
                "kind": KINDS[raw["parse_status"]],
                "source": raw["source"],
                "sender": raw["sender"],
                "account": (
                    {"id": str(account["id"]), "name": account["name"], "type": account["type"]}
                    if account
                    else None
                ),
                "received_at": iso_wib(raw["received_at"]),
                "drafts": [_draft(d) for d in drafts.get(raw["id"], [])],
                "llm": (
                    {
                        "provider": llm["provider"],
                        "model": llm["model"],
                        "mask_check": llm["mask_check"],
                        "masked_text": llm["masked_text"],
                        "masked_count": len(set(_PLACEHOLDER.findall(llm["masked_text"]))),
                    }
                    if llm
                    else None
                ),
                "duplicate_of": duplicate_of(conn, raw, drafts.get(raw["id"], [])),
                # The original text goes only to the owner, and only when there is no draft.
                "body": raw["body"] if failed else None,
                "failure_reason": failure_reason(raw, llm) if failed else None,
            }
        )
    return {"counts": review_counts(conn), "items": out}


def _locked_item(conn: repo.Conn, raw_id: UUID) -> dict[str, Any]:
    raw = rq.lock(conn, raw_id)
    if raw is None:
        raise ApiError(404, "not_found", "No such review item")
    if raw["parse_status"] not in rq.QUEUE_STATUSES:
        raise ApiError(409, "conflict", "This item is no longer in the review queue")
    return raw


def _confirmed_rows(conn: repo.Conn, ids: list[UUID]) -> list[dict[str, Any]]:
    rows = [tq.get(conn, tx_id) for tx_id in ids]
    return [transaction_obj(row) for row in rows if row is not None]


@router.post("/review/{raw_id}/confirm")
def confirm(conn: Conn, raw_id: UUID, body: ConfirmIn) -> dict[str, Any]:
    with conn.transaction():
        raw = _locked_item(conn, raw_id)
        draft_ids = {d["id"] for d in rq.drafts(conn, [raw_id])[raw_id]}
        kept: list[UUID] = []
        rules = []
        for entry in body.transactions:
            fields = entry.model_fields_set - {"id"}
            changes = {name: getattr(entry, name) for name in fields}
            for name in ("merchant", "note"):
                if name in changes:
                    changes[name] = clean_text(changes[name])
            check_refs(conn, entry.account_id, entry.category_id)
            if entry.id is not None:
                if entry.id not in draft_ids:
                    raise ApiError(422, "validation_error", "Unknown draft id for this item")
                if changes.get("occurred_at", True) is None:
                    changes.pop("occurred_at")
                tq.update(conn, entry.id, changes, confirm=True)
                tx_id = entry.id
            else:
                tx_id = tq.insert(
                    conn,
                    account_id=entry.account_id,
                    category_id=entry.category_id,
                    amount_idr=entry.amount_idr,
                    direction=entry.direction,
                    merchant=clean_text(entry.merchant),
                    occurred_at=entry.occurred_at or raw["received_at"],
                    note=clean_text(entry.note),
                    source="manual",
                    raw_message_id=raw_id,
                )
            kept.append(tx_id)
        rq.delete_drafts(conn, raw_id, keep=kept)
        rq.set_status(conn, raw_id, "parsed")
        confirmed = [tq.get(conn, tx_id) for tx_id in kept]
        if body.save_rule:
            for row in confirmed:
                if row and row["merchant"] and row["category_id"]:
                    rules.append(
                        rule_obj(tq.save_rule(conn, row["merchant"], row["category_id"], "edit"))
                    )
    return {"transactions": _confirmed_rows(conn, kept), "rules_saved": rules}


@router.post("/review/{raw_id}/discard")
def discard(conn: Conn, raw_id: UUID) -> dict[str, Any]:
    with conn.transaction():
        _locked_item(conn, raw_id)
        rq.delete_drafts(conn, raw_id)
        rq.set_status(conn, raw_id, "discarded")
    return {"id": str(raw_id), "status": "discarded"}


def _require_duplicate(conn: repo.Conn, raw: dict[str, Any]) -> list[dict[str, Any]]:
    drafts = rq.drafts(conn, [raw["id"]])[raw["id"]]
    if duplicate_of(conn, raw, drafts) is None:
        raise ApiError(409, "conflict", "This item is not a possible duplicate")
    return drafts


@router.post("/review/{raw_id}/keep-one")
def keep_one(conn: Conn, raw_id: UUID) -> dict[str, Any]:
    with conn.transaction():
        raw = _locked_item(conn, raw_id)
        _require_duplicate(conn, raw)
        rq.delete_drafts(conn, raw_id)
        rq.set_status(conn, raw_id, "duplicate")
    return {"id": str(raw_id), "status": "duplicate"}


@router.post("/review/{raw_id}/keep-both")
def keep_both(conn: Conn, raw_id: UUID) -> dict[str, Any]:
    with conn.transaction():
        raw = _locked_item(conn, raw_id)
        drafts = _require_duplicate(conn, raw)
        rq.confirm_drafts(conn, raw_id)
        rq.set_status(conn, raw_id, "parsed")
    return {"transactions": _confirmed_rows(conn, [d["id"] for d in drafts])}


@router.post("/sweep")
def sweep(
    conn: Conn, provider: Annotated[DraftProvider | None, Depends(get_provider)]
) -> dict[str, int]:
    """Called by the Review screen in the background after the list loads."""
    started = time.monotonic()
    processed = sweep_stale(
        conn, max_rows=SWEEP_ROWS, deadline=started + SWEEP_BUDGET_S, provider=provider
    )
    return {"processed": processed}
