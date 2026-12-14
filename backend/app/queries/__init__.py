"""SQL for the app endpoints, one module per area. Plain functions that take a connection.

Every query filters on OWNER_USER_ID and every insert sets it: the backend's
connection bypasses row-level security (CLAUDE.md).
"""

from uuid import UUID

from app.config import get_settings


def owner() -> UUID:
    return get_settings().owner_user_id


# The transaction object with its account and category (docs/api.md section 5).
TX_COLUMNS = """
    t.id, t.amount_idr, t.direction, t.merchant, t.occurred_at, t.status, t.source,
    t.is_transfer, t.transfer_peer_id, t.transfer_fee_for_id, t.note, t.raw_message_id,
    t.created_at, t.updated_at,
    a.id as account_id, a.name as account_name, a.type as account_type,
    c.id as category_id, c.name as category_name
"""
TX_FROM = """
    public.transactions t
    join public.accounts a on a.id = t.account_id
    left join public.categories c on c.id = t.category_id
"""
