"""Database access: one psycopg connection pool, opened on first use.

The connection (DATABASE_URL) is the `postgres` role through Supabase's
session pooler. That role bypasses row-level security, so the backend is the
only guard: every insert must set `user_id` from `OWNER_USER_ID` itself, and
no request may ever choose `user_id`.

The pool is synchronous on purpose: endpoints that use it are plain `def`
functions, which FastAPI runs in its thread pool. (Async psycopg cannot run on
Windows' default event loop, which `fastapi dev` uses on this machine.)
"""

from collections.abc import Iterator
from threading import Lock

from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

_pool: ConnectionPool[Connection[DictRow]] | None = None
_lock = Lock()


def get_pool() -> ConnectionPool[Connection[DictRow]]:
    """Return the pool, creating it on first call (so /health never needs a database)."""
    global _pool
    with _lock:
        if _pool is None:
            _pool = ConnectionPool(
                conninfo=get_settings().database_url.get_secret_value(),
                connection_class=Connection[DictRow],
                kwargs={
                    "row_factory": dict_row,
                    # No server-side prepared statements: they break behind a
                    # pooler in transaction mode, and cost nothing to skip here.
                    "prepare_threshold": None,
                },
                min_size=1,
                max_size=5,
                open=True,
            )
        return _pool


def get_conn() -> Iterator[Connection[DictRow]]:
    """FastAPI dependency: one connection per request.

    The block commits when the request succeeds and rolls back on an error.
    """
    with get_pool().connection() as conn:
        yield conn


def close_pool() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None
