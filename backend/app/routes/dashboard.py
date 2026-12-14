"""GET /dashboard: everything the Home screen shows, in one call (docs/api.md section 10)."""

import calendar
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app import repo
from app.auth import require_owner
from app.db import get_conn
from app.queries import budgets
from app.queries import dashboard as dq
from app.routes.transactions import list_transactions
from app.schemas import MONTH_PATTERN, account_ref
from app.timeutil import month_range, month_str, now_wib, parse_month

router = APIRouter(dependencies=[Depends(require_owner)])

NEAR_LIMIT_PCT = 80


def percent(part: int, whole: int) -> int:
    """Whole percent, rounded half up, in integers (never floats)."""
    return (part * 100 + whole // 2) // whole


@router.get("/dashboard")
def get_dashboard(
    conn: Annotated[repo.Conn, Depends(get_conn)],
    month: Annotated[str | None, Query(pattern=MONTH_PATTERN)] = None,
    recent_limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict[str, Any]:
    first = parse_month(month)
    start, end = month_range(first)
    today = now_wib().date()
    days_in_month = calendar.monthrange(first.year, first.month)[1]
    last = first.replace(day=days_in_month)
    if today < first:
        days_left = days_in_month
    elif today > last:
        days_left = 0
    else:
        days_left = days_in_month - today.day

    # The one idempotent write on a GET: copy last month's budgets once (see queries/budgets.py).
    budgets.ensure_month(conn, first)
    month_budgets = budgets.for_month(conn, first)
    budget_total = sum(b["amount_idr"] for b in month_budgets)

    totals = dq.totals(conn, start, end)
    spent = {row["category_id"]: row for row in dq.spent_by_category(conn, start, end)}
    budget_by_cat = {b["category_id"]: b for b in month_budgets}
    by_category = []
    for cat_id in spent.keys() | budget_by_cat.keys():
        spent_idr = spent[cat_id]["spent_idr"] if cat_id in spent else 0
        budget = budget_by_cat.get(cat_id)
        name = (budget or spent[cat_id])["category_name"]
        used = percent(spent_idr, budget["amount_idr"]) if budget else None
        by_category.append(
            {
                "category": {"id": str(cat_id), "name": name} if cat_id else None,
                "spent_idr": spent_idr,
                "budget_idr": budget["amount_idr"] if budget else None,
                "used_pct": used,
                "near_limit": used is not None and used >= NEAR_LIMIT_PCT,
            }
        )
    by_category.sort(
        key=lambda c: (-c["spent_idr"], c["category"]["name"] if c["category"] else "")
    )

    daily_end = min(today, last)
    daily = dq.daily(conn, start, end, first, daily_end) if daily_end >= first else []

    return {
        "month": month_str(first),
        "days_in_month": days_in_month,
        "days_left": days_left,
        "spent_idr": totals["spent_idr"],
        "income_idr": totals["income_idr"],
        "budget_total_idr": budget_total,
        "budget_used_pct": percent(totals["spent_idr"], budget_total) if budget_total else None,
        "review": dq.review_counts(conn),
        "by_category": by_category,
        "by_account": [
            {"account": account_ref(row), "out_idr": row["out_idr"], "in_idr": row["in_idr"]}
            for row in dq.by_account(conn, start, end)
        ],
        "daily": [
            {"date": row["date"].isoformat(), "spent_idr": row["spent_idr"]} for row in daily
        ],
        "recent": list_transactions(conn, month=month_str(first), limit=recent_limit)["items"],
    }
