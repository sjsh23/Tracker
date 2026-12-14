"""GET /cron/sweep: the daily safety net for the retry sweeper (docs/api.md section 4).

Called only by Vercel Cron (`crons` in backend/vercel.json), which sends
`Authorization: Bearer <CRON_SECRET>`. Hobby cron runs at most once a day.
"""

import hmac
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app import repo
from app.config import get_settings
from app.db import get_conn
from app.errors import ApiError
from app.llm import DraftProvider, get_provider
from app.pipeline import sweep_stale

router = APIRouter()

CRON_MAX_ROWS = 20
CRON_BUDGET_S = 45


def require_cron_secret(authorization: Annotated[str | None, Header()] = None) -> float:
    """Checked before any database access. Returns when the request started."""
    started = time.monotonic()
    secret = get_settings().cron_secret
    if secret is None or not secret.get_secret_value():
        raise ApiError(401, "unauthorized", "Cron secret not configured")
    expected = f"Bearer {secret.get_secret_value()}".encode()
    if not hmac.compare_digest((authorization or "").encode(), expected):
        raise ApiError(401, "unauthorized", "Missing or wrong Authorization")
    return started


@router.get("/cron/sweep")
def cron_sweep(
    started: Annotated[float, Depends(require_cron_secret)],
    provider: Annotated[DraftProvider | None, Depends(get_provider)],
    conn: Annotated[repo.Conn, Depends(get_conn)],
) -> dict[str, int]:
    processed = sweep_stale(
        conn, max_rows=CRON_MAX_ROWS, deadline=started + CRON_BUDGET_S, provider=provider
    )
    return {"processed": processed}
