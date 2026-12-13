# Supabase

The database for the expense tracker. The schema follows `docs/data-model.md`.

| File | What it does |
| --- | --- |
| `migrations/0001_initial_schema.sql` | Creates the ten tables, constraints, indexes, the `updated_at` trigger and row-level security. Run once per database. |
| `migrations/0002_transfers_retries_discard.sql` | Adds transfer links and fee rows, parse retry counters with the claim functions, and the `discarded` status. Run after 0001. |
| `seed.sql` | Adds your starter categories (including Fees, for transfer fees), this month's budgets and four accounts (Cash, BCA, GoPay, OVO). Safe to run again. |
| `checks/local_auth_stub.sql` | Local testing only: fakes the parts of Supabase a plain Postgres lacks. Never run it on Supabase. |
| `checks/rls_check.sql` | Local testing only: proves each user sees only their own rows, plus a few constraint checks. |
| `checks/supabase_rls_check.sql` | Run once on the real Supabase project: proves a second test user sees none of your rows. Read-only. |

## Before the seed: your user id

Every row belongs to a user. The seed needs yours:

1. Sign up once in the app (or add a user in the dashboard: Authentication > Users > Add user).
2. Copy your **User UID** from Authentication > Users.
3. In `seed.sql`, replace `00000000-0000-0000-0000-000000000000` on the `owner_id` line with it. Don't commit that change if the repo is public.

Put the same id in `.env` as `OWNER_USER_ID`.

## Option A: the Supabase SQL editor (simplest)

1. Dashboard > SQL Editor > New query.
2. Paste all of `migrations/0001_initial_schema.sql` and run it. Then the same for `0002_transfers_retries_discard.sql`. Migrations always run in number order.
3. Paste `seed.sql` (with your id filled in) and run it.
4. Create a second test user (Authentication > Users > Add user), paste its id into `checks/supabase_rls_check.sql`, and run that. "Success. No rows returned" means it passed.

## Option B: the Supabase CLI

The CLI is not installed globally; `npx supabase` runs it without installing.

```bash
npx supabase login
npx supabase link --project-ref <your-project-ref>   # from the project URL
npx supabase db push                                  # applies migrations/ in order
```

`db push` only runs migrations, not the seed. Run `seed.sql` in the SQL editor, or with `psql` and the connection string from Project Settings > Database:

```bash
psql "<connection string>" -v ON_ERROR_STOP=1 -f supabase/seed.sql
```

Later schema changes go in new files (`0002_...sql`, ...); never edit a migration that has already run.

## How row-level security works here

- Row-level security (RLS) is on for every table. Each table has four policies (select, insert, update, delete) that only allow rows where `user_id` is the logged-in user (`auth.uid()`). Someone not logged in (`anon`) sees nothing.
- The frontend talks to Supabase with the publishable key plus your login session, so RLS applies.
- The FastAPI backend connects to Postgres directly (`DATABASE_URL`, the `postgres` role), which skips RLS entirely. So the backend must set `user_id` from `OWNER_USER_ID` on every insert, and `DATABASE_URL` must never reach the frontend.

## Local check (Docker)

Runs everything against a throwaway Postgres 16 container. Needs Docker Desktop running. From the repo root in Git Bash:

```bash
export MSYS_NO_PATHCONV=1   # stops Git Bash rewriting /supabase paths
docker run -d --name tracker-pg -e POSTGRES_PASSWORD=pg postgres:16
docker exec tracker-pg pg_isready -U postgres   # repeat until "accepting connections"
docker cp supabase tracker-pg:/supabase
docker exec tracker-pg psql -U postgres -v ON_ERROR_STOP=1 -1 \
  -f /supabase/checks/local_auth_stub.sql \
  -f /supabase/migrations/0001_initial_schema.sql \
  -f /supabase/migrations/0002_transfers_retries_discard.sql \
  -f /supabase/seed.sql
docker exec tracker-pg psql -U postgres -v ON_ERROR_STOP=1 -f /supabase/checks/rls_check.sql
docker rm -f tracker-pg
```

The last check covers row-level security, constraints, transfer links and fees, and the claim functions. It prints `PASS: all schema and RLS checks passed`. Any problem stops with an error starting `FAIL:`. `rls_check.sql` expects a fresh database (it inserts fixed test rows), so recreate the container to rerun it.
