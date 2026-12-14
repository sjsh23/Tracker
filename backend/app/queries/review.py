"""The review queue: messages in review, llm or failed, with their drafts (docs/api.md 7)."""

from typing import Any
from uuid import UUID

from app.queries import TX_COLUMNS, TX_FROM, owner
from app.repo import Conn

Row = dict[str, Any]

QUEUE_STATUSES = ("review", "llm", "failed")
QUEUE_LIMIT = 100


def queue(conn: Conn) -> list[Row]:
    return conn.execute(
        "select id, source, sender, subject, body, received_at, parse_status, parse_attempts "
        "from public.raw_messages where user_id = %s and parse_status = any(%s) "
        "order by received_at desc, id desc limit %s",
        (owner(), list(QUEUE_STATUSES), QUEUE_LIMIT),
    ).fetchall()


def drafts(conn: Conn, raw_ids: list[UUID]) -> dict[UUID, list[Row]]:
    rows = conn.execute(
        f"select {TX_COLUMNS} from {TX_FROM} "
        "where t.user_id = %s and t.status = 'review' and t.raw_message_id = any(%s) "
        "order by t.occurred_at, t.created_at",
        (owner(), raw_ids),
    ).fetchall()
    found: dict[UUID, list[Row]] = {raw_id: [] for raw_id in raw_ids}
    for row in rows:
        found[row["raw_message_id"]].append(row)
    return found


def latest_llm_requests(conn: Conn, raw_ids: list[UUID]) -> dict[UUID, Row]:
    rows = conn.execute(
        "select distinct on (raw_message_id) raw_message_id, provider, model, masked_text, "
        "mask_check, response_json from public.llm_requests "
        "where user_id = %s and raw_message_id = any(%s) "
        "order by raw_message_id, created_at desc",
        (owner(), raw_ids),
    ).fetchall()
    return {row["raw_message_id"]: row for row in rows}


def duplicate_detail(conn: Conn, tx_id: UUID) -> Row | None:
    """The existing transaction a draft may duplicate, with its message's source and time."""
    return conn.execute(
        "select t.id, t.amount_idr, t.merchant, t.occurred_at, "
        "r.source as raw_source, r.sender as raw_sender, r.received_at as raw_received_at "
        "from public.transactions t left join public.raw_messages r on r.id = t.raw_message_id "
        "where t.id = %s and t.user_id = %s",
        (tx_id, owner()),
    ).fetchone()


def lock(conn: Conn, raw_id: UUID) -> Row | None:
    """The message, locked for this transaction, so two actions can't both resolve it."""
    return conn.execute(
        "select id, source, sender, subject, body, received_at, parse_status "
        "from public.raw_messages where id = %s and user_id = %s for update",
        (raw_id, owner()),
    ).fetchone()


def set_status(conn: Conn, raw_id: UUID, status: str) -> None:
    conn.execute(
        "update public.raw_messages set parse_status = %s where id = %s and user_id = %s",
        (status, raw_id, owner()),
    )


def delete_drafts(conn: Conn, raw_id: UUID, keep: list[UUID] | None = None) -> None:
    conn.execute(
        "delete from public.transactions where user_id = %s and raw_message_id = %s "
        "and status = 'review' and not (id = any(%s))",
        (owner(), raw_id, keep or []),
    )


def confirm_drafts(conn: Conn, raw_id: UUID) -> None:
    conn.execute(
        "update public.transactions set status = 'confirmed' "
        "where user_id = %s and raw_message_id = %s and status = 'review'",
        (owner(), raw_id),
    )
