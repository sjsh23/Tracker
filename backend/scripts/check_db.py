"""Check the Supabase database once after setup.

Run from backend/:  uv run python -m scripts.check_db

Connects with DATABASE_URL and prints what the migrations and seed created.
Read-only: it changes nothing.
"""

import sys

import psycopg

from app.config import get_settings

TABLES = [
    "parsers", "accounts", "categories", "budgets", "raw_messages",
    "transactions", "merchant_rules", "llm_requests", "model_runs", "insights",
]  # fmt: skip


def main() -> int:
    settings = get_settings()
    owner = settings.owner_user_id
    problems = []
    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        rls = dict(
            conn.execute(
                "select relname, relrowsecurity from pg_class "
                "where relnamespace = 'public'::regnamespace and relname = any(%s)",
                (TABLES,),
            ).fetchall()
        )
        missing = [t for t in TABLES if t not in rls]
        no_rls = [t for t in TABLES if t in rls and not rls[t]]
        print(f"tables: {len(rls)} of 10" + (f", missing {missing}" if missing else ""))
        print("row-level security: " + ("on for all" if not no_rls else f"OFF for {no_rls}"))
        problems += missing + no_rls

        funcs = conn.execute(
            "select count(*) from pg_proc where pronamespace = 'public'::regnamespace "
            "and proname in ('claim_raw_message', 'claim_stale_raw_messages')"
        ).fetchone()[0]
        print(f"claim functions (migration 0002): {funcs} of 2")
        if funcs != 2:
            problems.append("claim functions")

        user = conn.execute("select count(*) from auth.users where id = %s", (owner,)).fetchone()
        print(f"OWNER_USER_ID in auth.users: {'yes' if user[0] else 'NO'}")
        if not user[0]:
            problems.append("owner")

        for table, expected in (("categories", 7), ("accounts", 4)):
            n = conn.execute(
                f"select count(*) from public.{table} where user_id = %s", (owner,)
            ).fetchone()[0]
            print(f"{table}: {n} (seed: {expected})")
            if n != expected:
                problems.append(table)
        n = conn.execute(
            "select count(*) from public.budgets where user_id = %s and month = "
            "date_trunc('month', now() at time zone 'Asia/Jakarta')::date",
            (owner,),
        ).fetchone()[0]
        print(f"budgets this month: {n} (seed: 5)")

    print("OK" if not problems else f"PROBLEMS: {problems}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
