import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_pool

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health")
def health() -> dict[str, str]:
    """No auth and no database call, so it answers fast even after a cold start."""
    return {"status": "ok"}


@router.get("/health/db")
def health_db() -> JSONResponse:
    """No auth. Runs `select 1` to prove the database connection works.

    Answers only ok or error: no details, because anyone can call it. The log
    gets the exception class name only, since the message can contain the host.
    """
    try:
        with get_pool().connection(timeout=5) as conn:
            conn.execute("select 1").fetchone()
    except Exception as exc:
        logger.warning("Database check failed: %s", type(exc).__name__)
        return JSONResponse({"status": "error"}, status_code=503)
    return JSONResponse({"status": "ok"})
