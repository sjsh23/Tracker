# Build order

Work top to bottom. One step per Claude Code session: plan first, wait for approval, build, run the checks, commit. Tick a box only when its "Done when" line is true.

## Where we left off (16 December 2026)

Read this first in a new session, then the status line of the current step.

- Steps 1 to 4, 5a and 5b are done and ticked. Everything is committed and pushed to `main`; CI is green.
- **Current: step 5c** (Add screen, Review screen, PWA install). The plan is `docs/plans/5c.md`, approved by Josh with three changes (folded in). After the build: Josh's hosted check, `docs/deploy.md` part 10, then tick 5c and step 5.
- Hosted: backend `https://tracker-neon-beta.vercel.app` (Vercel, region `icn1`), frontend `https://tracker-lun6.vercel.app`, Supabase in Seoul. LLM: Cloudflare Workers AI, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `LLM_JSON_MODE=off`.
- Open items for Josh, not blocking:
  - Step 0, the receipt audit (`docs/receipt-audit.md`), gates step 6.
  - The GitHub repo is public; Josh was told and decides whether to make it private (then the CI check in `CLAUDE.md` needs a login).
  - `npm audit`: 4 moderate findings, all in the dev-only build chain `vite-plugin-pwa` > `workbox-build` > `glob` > `minimatch`. No non-breaking fix; `--force` would downgrade `vite-plugin-pwa` to 1.1.0. Decision: leave it and recheck when those packages update. Never run `npm audit fix --force` without asking.
  - `docs/prd.md` is out of date (see the note under step 3); Josh refreshes it.

Two exceptions to "top to bottom":

- Step 0 is Josh's and runs in parallel; it does not block steps 1 to 5.
- Step 6 (capture from real receipts) comes before step 7, but it is not a hard wall. If `docs/receipt-audit.md` is not ready when step 5 is done, work on step 7, switch to step 6 as soon as the audit is ready, then finish step 7. Reason: Gate 3 (4 weeks of use) and Gate 4 (3 months of data) only start counting once real capture works.

| Step | Needs real receipts? |
| --- | --- |
| 0. Receipt audit | Produces them |
| 1 to 3. Schema, API spec, setup | No (done) |
| 4. Ingest pipeline | No: messages with no parser go through masking and the LLM to review |
| 5. App screens, P0 | No |
| 6. Capture from real receipts | Yes, gated on `docs/receipt-audit.md` |
| 7. Improve, P1 | No (Back Tap needs real screenshots) |
| 8. Insights, P2 | Yes: about 3 months of real data |

## Step 0. Receipt audit (Josh, in parallel with steps 1 to 5; step 6 starts when it is done)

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

- [x] `backend/`: FastAPI, Pydantic, uv, pytest, ruff; `app/` package with `main.py`, `config.py` (reads `.env`), `db.py`.
- [x] `frontend/`: React, Vite, TypeScript, Tailwind, `vite-plugin-pwa`; Tailwind theme from `docs/design/tokens.css` and `docs/design/tailwind-theme.js`.
- [x] Supabase project created; migration and seed applied.
- [x] `.env` filled from `.env.example` (never committed).
- [x] GitHub repo; Actions workflow that runs ruff and pytest on every push.
- [x] Hosting connected: frontend and backend on Vercel Hobby, backend in `icn1` next to Supabase (`docs/deploy.md`).

Done when: `GET /health` and `GET /health/db` answer `ok` on the hosted backend and the hosted frontend shows a placeholder Home screen.

Status: done. Backend `https://tracker-neon-beta.vercel.app` (`/health` and `/health/db` ok, region `icn1`), frontend `https://tracker-lun6.vercel.app` ("Server online", `/review` loads), `check_db` OK through the transaction pooler.

Known stale docs: `docs/prd.md` still names Render, Cloudflare Pages, Groq and a Singapore region, and its phase table and gates no longer match this build order. Josh refreshes it separately; until then `CLAUDE.md` wins.

## Step 4. Ingest pipeline (no receipts needed)

There are no sender parsers yet, so every message takes the masking and LLM path to review. Parsers come in step 6.

- [x] `app/masking.py`: typed placeholders, the private value list (`MASK_NAMES`, `MASK_NUMBERS`), fail-closed check. Unit tests from the sample in `docs/prd.md` and fake test messages:
  - a card number becomes `[CARD_1]` and the message continues to the LLM;
  - `blocked` only for an unrecognized run of 4 or more digits, or a known personal value that survives masking (one test each).
- [x] `POST /ingest`: rate limit, size, token, validation; replay check, save raw message, claim, duplicate check. Parser lookup through `parsers.sender_match` (no parsers yet, so every message goes to the LLM step).
- [x] Inline LLM step (no background task): masking, then the LLM provider (Cloudflare Workers AI, OpenAI-compatible) with an 8 s timeout; `llm_requests` log. Unit tests with a mocked client: a timeout or error leaves the message `pending` with one attempt used; a good response saves `llm` drafts; `LLM_ENABLED=false` gives `failed`. No switch to force a timeout in production.
- [x] `sweep_stale(max_rows, budget_s)` helper: claims one row at a time with `claim_stale_raw_messages(1)`, and only while the row cap allows and at least the LLM timeout plus 2 s is left. Errors never fail the caller. Unit tests for the budget rule.
- [x] `/ingest` runs `sweep_stale` for 1 row after the new message is done, with what is left of a 20 s budget.
- [x] `GET /cron/sweep` (`Authorization: Bearer <CRON_SECRET>`, 20 rows, 45 s) and the `crons` entry in `backend/vercel.json` (`0 20 * * *`).

Done when: the backend checks pass; on the hosted backend, a fake test message sent with `curl` to `/ingest` ends as an `llm` draft within the request; `/cron/sweep` answers 200 with the secret and 401 without it. No real receipt needed (that is Gate 2, in step 6).

Status: done. Hosted check on 14 December 2026 (`docs/deploy.md` part 7): a fake message to `/ingest` became an `llm` draft (189.000, debit, TOKO CONTOH) within the request, `llm_requests.masked_text` showed placeholders only, and `/cron/sweep` answered 200 with the secret (it also processed a message an earlier test left pending) and 401 without it. LLM provider: Cloudflare Workers AI, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `LLM_JSON_MODE=off`.

## Step 5. App screens, P0 (no receipts needed)

Built in three parts, one session each, each with its own checks and commit. Step 5's "Done when" is checked at the end of 5c.

### 5a. Backend API for the P0 screens

- [x] Login check on every app endpoint (`app/auth.py`): `jwks` mode with PyJWT, `auth_server` mode as a fallback (`docs/api.md` section 2).
- [x] `GET /accounts`, `GET /categories`, `GET /categories/suggest`.
- [x] `GET /dashboard`, with budget carry forward.
- [x] Transactions: list (filters, search, pages, day totals, transfer pairs), get, create, update, delete, with `save_rule`.
- [x] Review queue: list (`duplicate_of`, `failure_reason`), confirm, discard, keep one, keep both.
- [x] `POST /sweep` (session auth, 3 rows, 30 s).

Done when: the backend checks pass (database tests included); on the hosted backend, a real session token gets 200 from `/dashboard` and `/review`, and no token gets 401 (`docs/deploy.md` part 8).

Status: done. Hosted check on 15 December 2026 (`docs/deploy.md` part 8): `/dashboard`, `/review`, `/transactions` and `/accounts` answered 200 with a session token and 401 without. Sign-ups are turned off in Supabase.

### 5b. Frontend shell, login, Home, Activity

- [x] App shell: router (react-router) with the five tabs (Home, Activity, Add, Review, Insights) and the floating tab bar from `docs/design/`; Review badge from `GET /dashboard`; bottom safe area for the installed PWA (`viewport-fit=cover`, `env(safe-area-inset-bottom)`). Insights is a placeholder screen until step 8.
- [x] Login with supabase-js; the API client sends the session token.
- [x] Home dashboard.
- [x] Activity: search as you type, filters, pages, edit and delete.

Done when: on the hosted frontend you log in, see the live dashboard and activity, and move between all five tabs.

Status: done. Hosted check on 16 December 2026 (`docs/deploy.md` part 9): login, Home, Activity search, filters and paging, edit, two-tap delete and all five tabs work on the laptop and the iPhone; the test data was removed with the cleanup SQL.

### 5c. Add, Review, PWA install

- [ ] Add screen, with the category suggestion and the "Next time..." rule hint.
- [ ] Review screen: "What the LLM saw" with placeholders highlighted; confirm, discard, keep one, keep both. It calls `POST /sweep` in the background after the list loads and reloads the list if anything was processed.
- [ ] PWA install on iPhone (manifest, icons, Add to Home Screen).

Done when: on the installed PWA on the iPhone, you log in, move between all five tabs, add a manual expense, and confirm an LLM draft that came from a `curl` test message; both show on Home and Activity. No real receipt needed (daily use is Gate 3, in step 6).

## Step 6. Capture from real receipts (Gates 2 and 3)

Starts when `docs/receipt-audit.md` exists and Gate 1 is decided (step 0). Until then, see the order rule at the top.

- [ ] Masking tests run again on the audit receipts in `docs/receipts/`.
- [ ] Set each real account's `sender_match` from the audit (SQL in `docs/deploy.md`, since the setup screens are in step 7).
- [ ] `app/parsers/<sender>.py` for every sender from the audit, each with unit tests from at least 5 samples (fake values) including refunds, top-ups and transfers.
- [ ] One iOS Shortcut per sender (Email and Message automations), documented in `docs/shortcuts.md`.
- [ ] If Gate 1 failed: the Back Tap screenshot flow (from step 7) moves here as the main way in.

Done when:

1. Gate 2: a real receipt lands in `transactions` in under a minute with no manual step. Tick the step here.
2. Gate 3: 4 weeks of daily use, with the success metrics in `docs/prd.md` measured. Recorded as a status line when the 4 weeks are over; they can overlap with step 7.

## Step 7. Improve, P1

- [ ] Setup screens and endpoints: edit categories, merchant rules and accounts (`docs/api.md` section 8); the Home settings button leads there.
- [ ] Backend: reject merchant rules shorter than 4 characters (the PWA already hides the rule hint for them, since 5c).
- [ ] Outline the "Rp" text in `public/favicon.svg` as paths (so it renders in Mulish everywhere), then regenerate the icons with `pwa-assets.config.mjs`.
- [ ] Budgets screen.
- [ ] Transfers (mark, undo, fee row).
- [ ] CSV export.
- [ ] Month-over-month view.
- [ ] Back Tap screenshot flow, unless step 6 already pulled it in.

Done when: each item works on manual data and test messages. Back Tap is the one item that needs the phone and real screenshots.

## Step 8. Insights, P2 (Gate 4)

Starts when there are about 3 months of clean, real data from step 6 (Gate 4).

Merchant classifier (moved from P1: it learns from your own categorized history), then forecasts, anomaly alerts, recurring bills, usage patterns, budget optimizer, nightly retraining job. See "Next feature: ML usage insights" in `docs/prd.md`.
