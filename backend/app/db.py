"""Database access: one small psycopg connection pool per instance, opened on first use.

The connection (DATABASE_URL) is the `postgres` role through Supabase's
transaction pooler (port 6543). That role bypasses row-level security, so the
backend is the only guard: every insert must set `user_id` from `OWNER_USER_ID`
itself, and no request may ever choose `user_id`.

Why the transaction pooler: on Vercel the backend runs in many short-lived
instances that freeze between requests. In session mode each open client
connection would hold a real Postgres connection until it timed out, and the
session pool is small. In transaction mode a Postgres connection is only lent
out for one transaction, so idle connections from frozen instances cost nothing.
The price is no session state between transactions:
- no server-side prepared statements (turned off below);
- no plain `SET`: use `SET LOCAL` inside a transaction;
- no `LISTEN`, no session advisory locks, no temp tables kept across transactions.

The pool holds at most 2 connections: enough for two concurrent requests in one
instance (Vercel's Fluid compute), while saving the TLS handshake on every call.
Each connection is checked before use, because one kept through a freeze may be dead.

Connections are in autocommit mode: each statement commits on its own, and a
block that must be atomic runs inside `with conn.transaction():`. That keeps no
transaction open by accident, for example during a Groq call.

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
                    "autocommit": True,
                    # No server-side prepared statements: the transaction pooler
                    # may run the next statement on a different Postgres connection.
                    "prepare_threshold": None,
                },
                min_size=1,
                max_size=2,
                max_idle=60,
                check=ConnectionPool.check_connection,
                open=True,
            )
        return _pool


def get_conn() -> Iterator[Connection[DictRow]]:
    """FastAPI dependency: one connection per request, in autocommit mode.

    Wrap writes that belong together in `with conn.transaction():`.
    """
    with get_pool().connection() as conn:
        yield conn


def close_pool() -> None:
    # Short timeout: Vercel allows only 500 ms of cleanup after SIGTERM.
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close(timeout=0.3)
            _pool = None
