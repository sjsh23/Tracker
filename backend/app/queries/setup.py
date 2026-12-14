"""Accounts, categories and the category suggestion for the Add screen."""

from typing import Any

from app.queries import owner
from app.repo import Conn

Row = dict[str, Any]


def accounts(conn: Conn) -> list[Row]:
    return conn.execute(
        "select id, name, type, sender_match, created_at from public.accounts "
        "where user_id = %s order by created_at, name",
        (owner(),),
    ).fetchall()


def categories(conn: Conn) -> list[Row]:
    """In creation order: the seed order (Food & drinks, Groceries, ...)."""
    return conn.execute(
        "select id, name, parent_id, created_at from public.categories "
        "where user_id = %s order by created_at, name",
        (owner(),),
    ).fetchall()


def rule_for_merchant(conn: Conn, merchant: str) -> Row | None:
    """The longest rule pattern that is a case-insensitive substring of the merchant."""
    return conn.execute(
        "select r.id, r.pattern, r.category_id, c.name as category_name "
        "from public.merchant_rules r join public.categories c on c.id = r.category_id "
        "where r.user_id = %s and strpos(lower(%s), lower(r.pattern)) > 0 "
        "order by length(r.pattern) desc, r.pattern limit 1",
        (owner(), merchant),
    ).fetchone()
