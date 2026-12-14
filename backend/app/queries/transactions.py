"""Transactions: list with filters and pages, one row, create, update, delete, rules."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from app.queries import TX_COLUMNS, TX_FROM, owner
from app.repo import Conn

Row = dict[str, Any]

_LIST_COLUMNS = (
    TX_COLUMNS
    + """,
    p.id as peer_id, p.amount_idr as peer_amount_idr,
    pa.id as peer_account_id, pa.name as peer_account_name, pa.type as peer_account_type,
    (select sum(f.amount_idr)::bigint from public.transactions f
     where f.transfer_fee_for_id = t.id) as fee_idr
"""
)
_LIST_FROM = (
    TX_FROM
    + """
    left join public.transactions p on p.id = t.transfer_peer_id and t.is_transfer
    left join public.accounts pa on pa.id = p.account_id
"""
)
_SOURCE_LABEL = "(case t.source when 'regex' then 'Auto' when 'llm' then 'LLM' else 'Manual' end)"


def _filters(
    *,
    start: datetime,
    end: datetime,
    account_id: UUID | None,
    category_id: UUID | None,
    q: str | None,
) -> tuple[list[str], dict[str, Any]]:
    """WHERE parts shared by the list and its day totals. Values are always parameters."""
    where = [
        "t.user_id = %(owner)s",
        "t.status = 'confirmed'",
        "t.occurred_at >= %(start)s",
        "t.occurred_at < %(end)s",
    ]
    params: dict[str, Any] = {"owner": owner(), "start": start, "end": end}
    if account_id:
        where.append("(t.account_id = %(account)s or pa.id = %(account)s)")
        params["account"] = account_id
    if category_id:
        where.append("t.category_id = %(category)s")
        params["category"] = category_id
    if q and q.strip():
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params["q"] = f"%{escaped}%"
        fields = ["t.merchant", "t.note", "c.name", "a.name", "pa.name", _SOURCE_LABEL]
        where.append("(" + " or ".join(f"{f} ilike %(q)s" for f in fields) + ")")
    return where, params


def list_page(
    conn: Conn,
    *,
    start: datetime,
    end: datetime,
    account_id: UUID | None = None,
    category_id: UUID | None = None,
    q: str | None = None,
    after: tuple[datetime, UUID] | None = None,
    limit: int = 50,
) -> tuple[list[Row], bool]:
    """Newest first. The credit side of a linked transfer is folded into its debit row.
    Returns the rows and whether there are more."""
    where, params = _filters(
        start=start, end=end, account_id=account_id, category_id=category_id, q=q
    )
    where.append(
        "not (t.is_transfer and t.transfer_peer_id is not null and t.direction = 'credit')"
    )
    if after:
        where.append("(t.occurred_at, t.id) < (%(after_at)s, %(after_id)s)")
        params["after_at"], params["after_id"] = after
    params["limit"] = limit + 1
    rows = conn.execute(
        f"select {_LIST_COLUMNS} from {_LIST_FROM} where {' and '.join(where)} "
        "order by t.occurred_at desc, t.id desc limit %(limit)s",
        params,
    ).fetchall()
    return rows[:limit], len(rows) > limit


def day_totals(
    conn: Conn,
    dates: list[date],
    *,
    start: datetime,
    end: datetime,
    account_id: UUID | None = None,
    category_id: UUID | None = None,
    q: str | None = None,
) -> list[Row]:
    """Spending and income per Jakarta date over every matching row, not just one page.
    Transfers are left out; fee rows count."""
    if not dates:
        return []
    where, params = _filters(
        start=start, end=end, account_id=account_id, category_id=category_id, q=q
    )
    where.append("(t.occurred_at at time zone 'Asia/Jakarta')::date = any(%(dates)s)")
    params["dates"] = dates
    return conn.execute(
        "select (t.occurred_at at time zone 'Asia/Jakarta')::date as date, "
        "coalesce(sum(t.amount_idr) filter "
        "  (where t.direction = 'debit' and not t.is_transfer), 0)::bigint as spent_idr, "
        "coalesce(sum(t.amount_idr) filter "
        "  (where t.direction = 'credit' and not t.is_transfer), 0)::bigint as income_idr "
        f"from {_LIST_FROM} where {' and '.join(where)} group by 1 order by 1 desc",
        params,
    ).fetchall()


def get(conn: Conn, tx_id: UUID, *, status: str | None = "confirmed") -> Row | None:
    """One transaction with its account and category. status=None finds drafts too."""
    sql = f"select {TX_COLUMNS} from {TX_FROM} where t.id = %(id)s and t.user_id = %(owner)s"
    if status:
        sql += " and t.status = %(status)s"
    return conn.execute(sql, {"id": tx_id, "owner": owner(), "status": status}).fetchone()


def fee_for(conn: Conn, tx: Row) -> Row | None:
    """The fee row of a transfer, from either side."""
    ids = [tx["id"]] + ([tx["transfer_peer_id"]] if tx["transfer_peer_id"] else [])
    return conn.execute(
        f"select {TX_COLUMNS} from {TX_FROM} "
        "where t.user_id = %s and t.transfer_fee_for_id = any(%s) limit 1",
        (owner(), ids),
    ).fetchone()


def account_exists(conn: Conn, account_id: UUID) -> bool:
    row = conn.execute(
        "select 1 from public.accounts where id = %s and user_id = %s", (account_id, owner())
    ).fetchone()
    return row is not None


def category_exists(conn: Conn, category_id: UUID) -> bool:
    row = conn.execute(
        "select 1 from public.categories where id = %s and user_id = %s", (category_id, owner())
    ).fetchone()
    return row is not None


def insert(
    conn: Conn,
    *,
    account_id: UUID,
    category_id: UUID | None,
    amount_idr: int,
    direction: str,
    merchant: str | None,
    occurred_at: datetime,
    note: str | None,
    source: str,
    raw_message_id: UUID | None = None,
) -> UUID:
    row = conn.execute(
        "insert into public.transactions (user_id, raw_message_id, account_id, category_id, "
        "amount_idr, direction, merchant, occurred_at, note, status, source) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'confirmed', %s) returning id",
        (
            owner(),
            raw_message_id,
            account_id,
            category_id,
            amount_idr,
            direction,
            merchant,
            occurred_at,
            note,
            source,
        ),
    ).fetchone()
    assert row is not None
    return row["id"]


UPDATABLE = (
    "amount_idr",
    "direction",
    "account_id",
    "merchant",
    "category_id",
    "occurred_at",
    "note",
)


def update(conn: Conn, tx_id: UUID, changes: dict[str, Any], *, confirm: bool = False) -> None:
    """Set the given columns (names checked against UPDATABLE); optionally confirm a draft."""
    sets = [f"{name} = %({name})s" for name in changes if name in UPDATABLE]
    if confirm:
        sets.append("status = 'confirmed'")
    if not sets:
        return
    conn.execute(
        f"update public.transactions set {', '.join(sets)} "
        "where id = %(id)s and user_id = %(owner)s",
        {**changes, "id": tx_id, "owner": owner()},
    )


def undo_transfer(conn: Conn, tx: Row) -> None:
    """Clear the transfer on both sides and delete the fee row (docs/api.md section 5)."""
    ids = [tx["id"]] + ([tx["transfer_peer_id"]] if tx["transfer_peer_id"] else [])
    conn.execute(
        "delete from public.transactions where user_id = %s and transfer_fee_for_id = any(%s)",
        (owner(), ids),
    )
    conn.execute(
        "update public.transactions set is_transfer = false, transfer_peer_id = null "
        "where user_id = %s and id = any(%s)",
        (owner(), ids),
    )


def delete(conn: Conn, tx_id: UUID) -> None:
    conn.execute("delete from public.transactions where id = %s and user_id = %s", (tx_id, owner()))


def save_rule(conn: Conn, merchant: str, category_id: UUID, created_from: str) -> Row:
    """Merchant rule: pattern is the merchant trimmed and lowercased; an existing
    rule with the same pattern gets the new category."""
    row = conn.execute(
        "with r as ("
        "  insert into public.merchant_rules (user_id, category_id, pattern, created_from) "
        "  values (%s, %s, lower(btrim(%s)), %s) "
        "  on conflict (user_id, pattern) do update "
        "  set category_id = excluded.category_id, created_from = excluded.created_from "
        "  returning id, pattern, category_id"
        ") select r.id, r.pattern, r.category_id, c.name as category_name "
        "from r join public.categories c on c.id = r.category_id",
        (owner(), category_id, merchant, created_from),
    ).fetchone()
    assert row is not None
    return row
