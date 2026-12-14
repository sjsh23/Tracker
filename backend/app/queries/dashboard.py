"""Home dashboard totals (docs/api.md section 10).

Spending and income: confirmed rows, transfers left out, fee rows counted.
Per account: every confirmed row, transfer sides included, fee rows left out
(the debit side already includes the fee).
"""

from datetime import date, datetime
from typing import Any

from app.queries import owner
from app.repo import Conn

Row = dict[str, Any]

_MONTH = (
    "t.user_id = %(owner)s and t.status = 'confirmed' "
    "and t.occurred_at >= %(start)s and t.occurred_at < %(end)s"
)


def totals(conn: Conn, start: datetime, end: datetime) -> Row:
    row = conn.execute(
        "select "
        "coalesce(sum(amount_idr) filter (where direction = 'debit'), 0)::bigint as spent_idr, "
        "coalesce(sum(amount_idr) filter (where direction = 'credit'), 0)::bigint as income_idr "
        f"from public.transactions t where {_MONTH} and not t.is_transfer",
        {"owner": owner(), "start": start, "end": end},
    ).fetchone()
    assert row is not None
    return row


def spent_by_category(conn: Conn, start: datetime, end: datetime) -> list[Row]:
    return conn.execute(
        "select t.category_id, c.name as category_name, sum(t.amount_idr)::bigint as spent_idr "
        "from public.transactions t left join public.categories c on c.id = t.category_id "
        f"where {_MONTH} and not t.is_transfer and t.direction = 'debit' "
        "group by t.category_id, c.name",
        {"owner": owner(), "start": start, "end": end},
    ).fetchall()


def by_account(conn: Conn, start: datetime, end: datetime) -> list[Row]:
    return conn.execute(
        "select a.id as account_id, a.name as account_name, a.type as account_type, "
        "coalesce(sum(t.amount_idr) filter (where t.direction = 'debit'), 0)::bigint as out_idr, "
        "coalesce(sum(t.amount_idr) filter (where t.direction = 'credit'), 0)::bigint as in_idr "
        "from public.transactions t join public.accounts a on a.id = t.account_id "
        f"where {_MONTH} and t.transfer_fee_for_id is null "
        "group by a.id, a.name, a.type order by out_idr desc, a.name",
        {"owner": owner(), "start": start, "end": end},
    ).fetchall()


def daily(conn: Conn, start: datetime, end: datetime, first: date, last: date) -> list[Row]:
    """One row per Jakarta date from `first` to `last`, zero on days without spending."""
    return conn.execute(
        "select d::date as date, coalesce(s.spent_idr, 0)::bigint as spent_idr "
        "from generate_series(%(first)s::date, %(last)s::date, interval '1 day') d "
        "left join ("
        "  select (t.occurred_at at time zone 'Asia/Jakarta')::date as day, "
        "  sum(t.amount_idr) as spent_idr from public.transactions t "
        f"  where {_MONTH} and not t.is_transfer and t.direction = 'debit' group by 1"
        ") s on s.day = d::date order by d",
        {"owner": owner(), "start": start, "end": end, "first": first, "last": last},
    ).fetchall()


def review_counts(conn: Conn) -> dict[str, int]:
    row = conn.execute(
        "select count(*) as total, "
        "count(*) filter (where parse_status = 'llm') as llm_drafts, "
        "count(*) filter (where parse_status = 'review') as possible_duplicates, "
        "count(*) filter (where parse_status = 'failed') as failed "
        "from public.raw_messages where user_id = %s "
        "and parse_status in ('review', 'llm', 'failed')",
        (owner(),),
    ).fetchone()
    assert row is not None
    return {key: int(value) for key, value in row.items()}
