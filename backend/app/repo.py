"""All SQL for the ingest pipeline. Plain functions that take a connection.

The connection is the `postgres` role, which bypasses row-level security, so
every query filters on the owner and every insert sets `user_id` from
OWNER_USER_ID itself (CLAUDE.md). Connections are in autocommit mode: a block
that must be atomic runs inside `with conn.transaction():` at the caller.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from app.config import get_settings

Conn = Connection[DictRow]
Row = dict[str, Any]

# How far back a byte-identical message from the same sender counts as a Shortcut retry.
REPLAY_WINDOW = "10 minutes"
# docs/api.md step 4: same amount within 2 minutes is a possible duplicate.
DUPLICATE_WINDOW = "2 minutes"


def _owner() -> UUID:
    return get_settings().owner_user_id


# --- raw messages -----------------------------------------------------------


def find_replay(conn: Conn, sender: str | None, body: str) -> Row | None:
    return conn.execute(
        "select * from public.raw_messages "
        "where user_id = %s and sender is not distinct from %s and body = %s "
        f"and created_at > now() - interval '{REPLAY_WINDOW}' "
        "order by created_at limit 1",
        (_owner(), sender, body),
    ).fetchone()


def insert_raw_message(
    conn: Conn,
    *,
    source: str,
    sender: str | None,
    subject: str | None,
    body: str,
    received_at: datetime | None,
    parser_id: UUID | None,
) -> Row:
    row = conn.execute(
        "insert into public.raw_messages "
        "(user_id, parser_id, source, sender, subject, body, received_at) "
        "values (%s, %s, %s, %s, %s, %s, coalesce(%s, now())) returning *",
        (_owner(), parser_id, source, sender, subject, body, received_at),
    ).fetchone()
    assert row is not None
    return row


def claim_raw_message(conn: Conn, raw_id: UUID) -> Row | None:
    return conn.execute("select * from public.claim_raw_message(%s)", (raw_id,)).fetchone()


def claim_one_stale(conn: Conn) -> Row | None:
    """Claim the oldest stale pending message (and mark exhausted ones failed)."""
    return conn.execute("select * from public.claim_stale_raw_messages(1)").fetchone()


def set_status_if_pending(conn: Conn, raw_id: UUID, status: str) -> bool:
    """Set the final status, only if nobody else finished the message first."""
    cur = conn.execute(
        "update public.raw_messages set parse_status = %s "
        "where id = %s and user_id = %s and parse_status = 'pending'",
        (status, raw_id, _owner()),
    )
    return cur.rowcount == 1


def get_status(conn: Conn, raw_id: UUID) -> str:
    row = conn.execute(
        "select parse_status from public.raw_messages where id = %s and user_id = %s",
        (raw_id, _owner()),
    ).fetchone()
    assert row is not None
    return row["parse_status"]


# --- lookups ----------------------------------------------------------------


def active_parsers(conn: Conn) -> list[Row]:
    return conn.execute(
        "select id, name, sender_match from public.parsers where user_id = %s and active",
        (_owner(),),
    ).fetchall()


def parser_name(conn: Conn, parser_id: UUID) -> str | None:
    row = conn.execute(
        "select name from public.parsers where id = %s and user_id = %s and active",
        (parser_id, _owner()),
    ).fetchone()
    return row["name"] if row else None


def accounts_with_sender(conn: Conn) -> list[Row]:
    return conn.execute(
        "select id, name, type, sender_match from public.accounts "
        "where user_id = %s and sender_match is not null",
        (_owner(),),
    ).fetchall()


def category_for_merchant(conn: Conn, merchant: str | None) -> UUID | None:
    """The longest merchant rule that is a case-insensitive substring of the merchant wins."""
    if not merchant:
        return None
    row = conn.execute(
        "select category_id from public.merchant_rules "
        "where user_id = %s and strpos(lower(%s), lower(pattern)) > 0 "
        "order by length(pattern) desc, pattern limit 1",
        (_owner(), merchant),
    ).fetchone()
    return row["category_id"] if row else None


def find_duplicate(
    conn: Conn,
    *,
    raw_id: UUID,
    amount_idr: int,
    occurred_at: datetime,
    account_id: UUID,
    sender: str | None,
    body: str,
) -> UUID | None:
    """docs/api.md step 4: same amount within 2 minutes, from another message, and either
    the same account or the same sender with a different body."""
    row = conn.execute(
        "select t.id from public.transactions t "
        "left join public.raw_messages r on r.id = t.raw_message_id "
        "where t.user_id = %(owner)s and t.amount_idr = %(amount)s "
        f"and t.occurred_at between %(at)s - interval '{DUPLICATE_WINDOW}' "
        f"and %(at)s + interval '{DUPLICATE_WINDOW}' "
        "and t.raw_message_id is distinct from %(raw)s "
        "and (t.account_id = %(account)s "
        "     or (%(sender)s::text is not null and r.sender = %(sender)s and r.body <> %(body)s)) "
        "order by abs(extract(epoch from t.occurred_at - %(at)s)) limit 1",
        {
            "owner": _owner(),
            "amount": amount_idr,
            "at": occurred_at,
            "raw": raw_id,
            "account": account_id,
            "sender": sender,
            "body": body,
        },
    ).fetchone()
    return row["id"] if row else None


# --- writes -----------------------------------------------------------------


def insert_transaction(
    conn: Conn,
    *,
    raw_id: UUID,
    account_id: UUID,
    category_id: UUID | None,
    amount_idr: int,
    direction: str,
    merchant: str | None,
    occurred_at: datetime,
    status: str,
    source: str,
) -> Row:
    row = conn.execute(
        "insert into public.transactions (user_id, raw_message_id, account_id, category_id, "
        "amount_idr, direction, merchant, occurred_at, status, source) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning *",
        (
            _owner(),
            raw_id,
            account_id,
            category_id,
            amount_idr,
            direction,
            merchant,
            occurred_at,
            status,
            source,
        ),
    ).fetchone()
    assert row is not None
    return row


def insert_llm_request(
    conn: Conn,
    *,
    raw_id: UUID,
    provider: str,
    model: str,
    masked_text: str,
    response_json: dict[str, Any] | None,
    mask_check: str,
) -> None:
    conn.execute(
        "insert into public.llm_requests "
        "(user_id, raw_message_id, provider, model, masked_text, response_json, mask_check) "
        "values (%s, %s, %s, %s, %s, %s, %s)",
        (
            _owner(),
            raw_id,
            provider,
            model,
            masked_text,
            Jsonb(response_json) if response_json is not None else None,
            mask_check,
        ),
    )


def transactions_for_message(conn: Conn, raw_id: UUID) -> list[Row]:
    return conn.execute(
        "select id, amount_idr, direction, merchant, occurred_at, status "
        "from public.transactions where raw_message_id = %s and user_id = %s "
        "order by occurred_at, created_at",
        (raw_id, _owner()),
    ).fetchall()
