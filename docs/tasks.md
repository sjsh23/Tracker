# Build order

Work top to bottom. One step per Claude Code session: plan first, wait for approval, build, run the checks, commit. Tick a box only when its "Done when" line is true.

## Step 0. Receipt audit (Josh, in parallel with steps 1 to 3)

- [ ] List every account used for spending (BCA, e-wallets, credit card, Gojek, Grab, Shopee).
- [ ] Make one small real transaction on each and record what arrives: email, SMS, push only, or nothing.
- [ ] Save 3 to 5 real receipts per sender into `docs/receipts/<sender>/`, with names, account numbers and balances replaced by fake values. Never commit real ones.
- [ ] Confirm a Shortcuts Email automation fires for the inbox the receipts land in.
- [ ] Write the results into `docs/receipt-audit.md`.

Done when: Gate 1 is decided (most spending by value arrives as email or SMS, or the plan shifts to screenshots and manual add).

## Step 1. Database schema (SQL migration)

Files: `supabase/migrations/0001_initial_schema.sql`, `supabase/seed.sql`, `supabase/README.md`.

- [x] Use `gen_random_uuid()` for ids.
- [x] Create the ten tables from `docs/data-model.md` in dependency order: parsers, accounts, categories, budgets, raw_messages, transactions, merchant_rules, llm_requests, model_runs, insights.
- [x] Every table: `id`, `user_id` (default `auth.uid()`, FK `auth.users` on delete cascade), `created_at`.
- [x] `text` + `CHECK` lists for status columns; `amount_idr bigint > 0` plus `direction`.
- [x] Foreign keys with the delete rules in `docs/data-model.md`.
- [x] Unique constraints and the indexes listed in `docs/data-model.md`, plus an index on every remaining FK column.
- [x] `updated_at` trigger on `transactions`.
- [x] Row-level security on all tables, four policies each.
- [x] Seed file with one `owner_id` variable at the top (a DO block, so it runs in the SQL editor too), categories, this month's budgets and four accounts.
- [x] README: how to run it in the Supabase SQL editor and with `supabase db push`.

Done when: both files run without errors on a fresh local Postgres (with a stand-in `auth` schema) and on the Supabase project, and a query as a second test user returns none of the owner's rows.

Status: passes on local Postgres 16 in Docker (`supabase/checks/`). The Supabase project run waits for step 3, where the project is created.

## Step 2. API spec

File: `docs/api.md`.

- [x] `POST /ingest` (token header `X-Ingest-Token`): request body, responses, duplicate and error cases.
- [x] Transactions: list (filters: month, account, category, search), get, create (manual), update, delete, mark as transfer.
- [x] Review queue: list, confirm (with edited fields), discard, keep one or keep both for duplicates.
- [x] Categories, merchant rules, budgets (by month), accounts: list and edit.
- [x] Dashboard summary: month total, budget used, spending by category, recent transactions.
- [x] CSV export.
- [x] Auth: every endpoint except `/ingest` needs a Supabase session JWT.

Done when: every screen in `docs/design/` can be built from these endpoints alone.

Status: done. Section 13 of `docs/api.md` maps every element of the five screens to an endpoint. The spec needed migration `0002_transfers_retries_discard.sql` (transfer links and fees, parse retries, `discarded` status), checked locally like step 1.

## Step 3. Repo and project setup

- [ ] `backend/`: FastAPI, Pydantic, uv, pytest, ruff; `app/` package with `main.py`, `config.py` (reads `.env`), `db.py`.
- [ ] `frontend/`: React, Vite, TypeScript, Tailwind, `vite-plugin-pwa`; Tailwind theme from `docs/design/tokens.css` and `docs/design/tailwind-theme.js`.
- [ ] Supabase project created; migration and seed applied.
- [ ] `.env` filled from `.env.example` (never committed).
- [ ] GitHub repo; Actions workflow that runs ruff and pytest on every push.
- [ ] Hosting connected: frontend on Vercel or Cloudflare Pages, backend on Render, Railway or Fly.io.

Done when: `GET /health` answers on the hosted backend and the hosted frontend shows a placeholder Home screen.

## Step 4. First vertical slice (Gate 2)

- [ ] `app/masking.py`: placeholders, private config list, fail-closed check; unit tests with the sample from `docs/prd.md` and the audit receipts.
- [ ] `app/parsers/<first_sender>.py` with unit tests from `docs/receipts/`.
- [ ] `POST /ingest`: check token, save raw message, duplicate check, parse, save transaction.
- [ ] Test that a message with no regex match reaches `llm` or `failed` without the sweeper.
- [ ] One iOS Shortcut for that sender, documented in `docs/shortcuts.md`.

Done when: a real receipt lands in `transactions` in under a minute with no manual step.

## Step 5. Core v1, P0 (Gate 3)

- [ ] Parsers for every sender from the audit.
- [ ] Masked LLM step (Groq free tier), results always to review; `llm_requests` log.
- [ ] Review queue API and screen (shows "What the LLM saw").
- [ ] Transactions screen with search and filters; manual Add screen.
- [ ] Home dashboard; login.
- [ ] PWA install on iPhone (manifest, icons, Add to Home Screen).

Done when: 4 weeks of daily use, with the success metrics in `docs/prd.md` measured.

## Step 6. Improve, P1 (Gate 4)

Back Tap screenshot flow, budgets screen, transfers, merchant classifier, CSV export, month-over-month view.

Done when: about 3 months of clean data.

## Step 7. Insights, P2

Forecasts, anomaly alerts, recurring bills, usage patterns, budget optimizer, nightly retraining job. See "Next feature: ML usage insights" in `docs/prd.md`.
