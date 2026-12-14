"""Budgets: one row per category per month, carried forward on first read.

Carry forward (docs/api.md section 9) is the one write a GET may do, on purpose:
when a month up to the current one has no budget rows, the first read copies the
rows of the latest earlier month that has any. The unique key
(user_id, category_id, month) and `on conflict do nothing` make it idempotent,
even when two reads race. Future months are never filled.
"""

from datetime import date
from typing import Any

from app.queries import owner
from app.repo import Conn
from app.timeutil import current_month

Row = dict[str, Any]


def ensure_month(conn: Conn, month: date) -> date | None:
    """Carry budgets forward into `month` if needed. Returns the source month if it copied."""
    if month > current_month():
        return None
    with conn.transaction():
        has_rows = conn.execute(
            "select 1 from public.budgets where user_id = %s and month = %s limit 1",
            (owner(), month),
        ).fetchone()
        if has_rows:
            return None
        source = conn.execute(
            "select max(month) as month from public.budgets where user_id = %s and month < %s",
            (owner(), month),
        ).fetchone()
        if not source or source["month"] is None:
            return None
        copied = conn.execute(
            "insert into public.budgets (user_id, category_id, month, amount_idr) "
            "select user_id, category_id, %s, amount_idr from public.budgets "
            "where user_id = %s and month = %s "
            "on conflict (user_id, category_id, month) do nothing",
            (month, owner(), source["month"]),
        )
        return source["month"] if copied.rowcount else None


def for_month(conn: Conn, month: date) -> list[Row]:
    return conn.execute(
        "select b.id, b.category_id, c.name as category_name, b.amount_idr "
        "from public.budgets b join public.categories c on c.id = b.category_id "
        "where b.user_id = %s and b.month = %s order by c.created_at, c.name",
        (owner(), month),
    ).fetchall()
