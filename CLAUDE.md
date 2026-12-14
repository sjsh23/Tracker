# Expense tracker

A personal expense tracker for one user (Josh) on iPhone, in Indonesia, in IDR. iOS Shortcuts forward bank and e-wallet receipts (email and SMS) to a FastAPI backend, which saves them, parses them into transactions and stores them in Supabase. A PWA, installed from Safari to the Home Screen, shows spending, a review queue and manual entry. No App Store release.

## Read first

- `docs/tasks.md`: the build order. Work on the first unticked step only, with the two exceptions at the top of that file: step 0 is Josh's and runs in parallel, and step 7 may run before step 6 while the receipt audit is pending.
- `docs/prd.md`: product requirements (goals, requirements F1 to F28, masking design, risks).
- `docs/data-model.md`: the schema. It wins over `docs/prd.md` where they differ.
- `docs/design/README.md`: the approved UI and its rules.

## Stack

| Layer | Choice |
| --- | --- |
| Capture | iOS Shortcuts: Email and Message triggers, Back Tap for screenshots (P1) |
| Backend | Python 3.12, FastAPI, Pydantic, uv, pytest, ruff (`backend/`) |
| Database and auth | Supabase: Postgres, Auth, row-level security (`supabase/`) |
| LLM parser | Any OpenAI-compatible chat API, set by `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`. Now Cloudflare Workers AI free plan, `@cf/meta/llama-3.3-70b-instruct-fp8-fast` with `LLM_JSON_MODE=off` (the default; Cloudflare's JSON mode garbled its answers, so the backend refuses to start with Cloudflare and `json_object`), JSON by prompt plus Pydantic check, masked text only |
| Frontend | React, Vite, TypeScript, Tailwind, vite-plugin-pwa (`frontend/`) |
| Hosting | Vercel Hobby, two projects from this repo: `backend/` (FastAPI preset, `backend/vercel.json`, function region `icn1` Seoul, next to Supabase) and `frontend/` (Vite preset, `frontend/vercel.json`). See `docs/deploy.md` |
| ML (P2) | scikit-learn, statsmodels, PuLP, nightly job |

## Decisions since the PRD

- Budgets live in a `budgets` table (category, month, amount), not in `categories`. See `docs/data-model.md`.
- Frontend is React + Vite + Tailwind, because the approved Stitch design is written in Tailwind classes.
- The design is Rupiah Minimal, dark only (`docs/design/`).
- `raw_messages.parser_id` is a foreign key to `parsers`; `insights.transaction_id` is an optional link to one transaction.
- The backend connects to Postgres directly with psycopg (`DATABASE_URL`, the `postgres` role through Supabase's transaction pooler, port 6543) and writes plain SQL. That role bypasses row-level security, so the backend sets `user_id` from `OWNER_USER_ID` on every insert and never lets a request choose it. The pool is synchronous (endpoints that use it are plain `def`), holds at most 2 connections per instance, and opens on first use.
- Transaction pooler rules: no server-side prepared statements (`prepare_threshold=None`), no plain `SET` (use `SET LOCAL` inside a transaction), no `LISTEN`, no session advisory locks, no temp tables across transactions.
- Vercel runs the backend as functions: nothing may run after the response is sent (no FastAPI background tasks). `/ingest` runs regex, masking and the LLM call inline, with an 8 s LLM timeout; a failed LLM call (including Cloudflare's daily limit, HTTP 429) leaves the message `pending` for the sweeper.
- The retry sweeper is one helper, `sweep_stale`, run after the new message in `/ingest` (1 row), from `POST /sweep` (the Review screen, 3 rows) and from a daily Vercel Cron (`GET /cron/sweep`, `CRON_SECRET`). Hobby cron runs at most once a day. GETs never sweep.
- The `/ingest` rate limit is in memory, so on Vercel it is per instance and resets on a cold start. The token is the real guard.
- Vercel functions run in UTC and `TZ` is not set there: always convert to Asia/Jakarta explicitly (`WIB` from `app/timeutil.py` in Python, `at time zone 'Asia/Jakarta'` in SQL), never rely on the server's local time.
- Cold starts on Vercel take seconds; the PWA shows "Waking the server" meanwhile. `GET /health/db` checks the database connection after a deploy.
- Supabase keys are the new publishable key (frontend, and the `apikey` header); the legacy anon and service_role keys are not used. The backend needs no secret key.
- Tailwind is 3.4, because `docs/design/tailwind-theme.js` is a v3 config. Fonts come from `@fontsource` (bundled, work offline).

## Rules that must not be broken

- Privacy: nothing goes to an LLM unless it passed masking. Names, account and card numbers, phone numbers, emails, reference IDs, balances and amounts become typed placeholders such as `[AMOUNT_1]`. The placeholder map lives in memory for one request and is never stored or logged.
- Masking fails closed: if a run of 4 or more digits or a known personal value survives masking, skip the LLM call and send the message to review.
- LLM output never becomes a confirmed transaction on its own: it always goes to the review queue.
- Save the raw message before parsing, so a parser bug never loses data.
- Money is whole rupiah in `bigint`, always positive, with `direction` (`debit` or `credit`) carrying the sign. Never floats.
- Never commit secrets, `.env`, or real receipts. Test receipts in `docs/receipts/` use fake names and numbers.
- `/ingest` requires the `X-Ingest-Token` header; every other endpoint requires a Supabase session.

## How to work

- Start every step in plan mode: list the files you will create or change and the checks you will run, then wait for approval.
- One step from `docs/tasks.md` per session. Tick its boxes in `docs/tasks.md` when its "Done when" line is true.
- Write tests with the code: every parser and the masking module get unit tests built from samples in `docs/receipts/`.
- Run `ruff check`, `ruff format --check` and `pytest` before saying backend work is done; run `npm run build` for frontend work.
- Ask before adding a dependency that is not in the stack above.
- Suggest a commit message at the end of each step; commit only when asked. Commit messages have no `Co-Authored-By` or other Claude attribution line. Push to `main` only when asked.
- After a push, check CI: `gh` is not installed, but while the repo is public the Actions API answers without login (`curl https://api.github.com/repos/sjsh23/Tracker/actions/runs?head_sha=<sha>`).
- Step 5 is built in parts (5a, 5b, 5c in `docs/tasks.md`), one per session. Tick a part only after Josh reports its hosted check, and record his results in the part's status line.
- Database tests (`-m db`, 37 of them) need a throwaway Postgres: start Docker Desktop, run the "Local check" container from `supabase/README.md` with `-p 54329:5432`, apply the stub and migrations, then `TEST_DATABASE_URL=postgresql://postgres:pg@localhost:54329/postgres uv run pytest`. Without it they skip; CI always runs them. Remove the container afterwards.
- Never type Josh's password into the app or any form: login checks are his. Commands that need a secret read it with `read -s`.
- Explain changes in plain terms: Josh knows Python, SQL and ML well, and is newer to web backends, Supabase and frontend tooling.

## Writing style

- No em dashes or en dashes in any text you write (code comments, docs, UI copy, commit messages). Use commas, colons or parentheses.
- UI copy is English, sentence case, short. Money as `Rp 4.312.500`.

## Environment

- Development is on Windows. Use Git Bash or PowerShell commands that work on Windows; no macOS-only tooling. There is no Mac, so no Xcode.
- Settings live in one `.env` at the repo root, shared by backend and frontend (`frontend/vite.config.ts` sets `envDir: '..'`).
- Commands:
  - Backend (from `backend/`): run `uv run fastapi dev app/main.py`; checks `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`; add a package `uv add <name>` (ask first); database check `uv run python -m scripts.check_db`.
  - Frontend (from `frontend/`): run `npm run dev` (http://localhost:5173); build `npm run build`.
  - Database: paste migrations into the Supabase SQL editor in number order, or `npx supabase link` then `npx supabase db push`. Local check in Docker: see `supabase/README.md`.
  - CI: `.github/workflows/ci.yml` runs the backend checks and the frontend build on every push.
