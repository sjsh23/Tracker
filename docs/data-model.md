# Data model

Ten Postgres tables in Supabase. This file is the source of truth for the schema: it replaces the data model table and ERD in `docs/prd.md` where they differ.

Change from the PRD: budgets moved out of `categories.monthly_budget_idr` into their own `budgets` table, one row per category per month, so budget history is kept for the Insights budget optimizer.

Migrations: `supabase/migrations/0001_initial_schema.sql` (everything below unless marked), then `0002_transfers_retries_discard.sql` (columns and functions marked "0002", added for `docs/api.md`).

## Conventions (apply to every table)

- `id uuid primary key default gen_random_uuid()`
- `user_id uuid not null default auth.uid() references auth.users (id) on delete cascade`
- `created_at timestamptz not null default now()`
- Status-like columns are `text` with a `CHECK (col in (...))` list, not Postgres enums, so adding a value is a one-line migration.
- Money is whole rupiah in `bigint`, always positive (`amount_idr > 0`). The sign lives in `direction` (`debit` or `credit`).
- Timestamps are `timestamptz`. The app shows them in Asia/Jakarta.
- Row-level security is on for every table (see the end of this file).

## ERD

```mermaid
erDiagram
  parsers ||--o{ raw_messages : "parses"
  raw_messages ||--o{ transactions : "produces"
  raw_messages ||--o{ llm_requests : "logged as"
  accounts ||--o{ transactions : "moves money"
  categories ||--o{ transactions : "classifies"
  categories ||--o{ categories : "parent of"
  categories ||--o{ merchant_rules : "assigned by"
  categories ||--o{ budgets : "budgeted in"
  transactions ||--o{ insights : "flagged by"
  transactions |o--o| transactions : "transfer peer"
  transactions ||--o{ transactions : "fee for"
  model_runs ||--o{ insights : "produces"
```

## Tables

Columns below leave out `id`, `user_id` and `created_at`, which every table has.

### parsers
Which parser handles which sender, for debugging and re-parsing.

| Column | Type | Rules |
| --- | --- | --- |
| sender_match | text | not null; an email address, domain or SMS sender ID |
| name | text | not null; the Python module name, for example `bca_email` |
| version | int | not null, default 1 |
| active | boolean | not null, default true |

Unique: `(user_id, name)`.

### accounts
Where money moved from or to.

| Column | Type | Rules |
| --- | --- | --- |
| name | text | not null (BCA, GoPay, OVO, Cash) |
| type | text | not null; check in (`bank`, `ewallet`, `cash`, `card`) |
| sender_match | text | null; links incoming messages to this account |

Unique: `(user_id, name)`.

Matching `sender_match` (accounts and parsers alike, `backend/app/senders.py`): both sides are compared lowercased, and a sender written as `Name <address>` counts as the address.

- A pattern with `@` is an email address and must equal the sender's address.
- A pattern with a `.` but no `@` is a domain: the sender's domain must equal it or end with `.` plus it (`bca.co.id` matches `info@klikbca.bca.co.id`).
- Any other pattern is an SMS sender ID and must equal the sender.

When several rows match, the most specific wins: address, then domain, then SMS ID, and within one kind the longest pattern.

### categories
Category tree.

| Column | Type | Rules |
| --- | --- | --- |
| parent_id | uuid | null; FK `categories.id` on delete set null |
| name | text | not null |

Unique: `(user_id, name)`.

### budgets (new)
One budget per category per month.

| Column | Type | Rules |
| --- | --- | --- |
| category_id | uuid | not null; FK `categories.id` on delete cascade |
| month | date | not null; always the first day of the month (check `extract(day from month) = 1`) |
| amount_idr | bigint | not null; check `amount_idr > 0` |

Unique: `(user_id, category_id, month)`.

Carry forward (done by the API, not the database): when a month up to the current one has no budget rows, the first read copies the rows of the latest earlier month that has any. Future months are never filled automatically. See `docs/api.md`, section 9.

### raw_messages
Every incoming message, saved before parsing.

| Column | Type | Rules |
| --- | --- | --- |
| parser_id | uuid | null; FK `parsers.id` on delete set null |
| source | text | not null; check in (`email`, `sms`, `screenshot`, `manual`) |
| sender | text | null |
| subject | text | null |
| body | text | not null |
| received_at | timestamptz | not null |
| parse_status | text | not null, default `pending`; check in (`pending`, `parsed`, `llm`, `review`, `failed`, `duplicate`, `discarded`). `discarded` added in 0002 |
| parse_attempts | int | 0002. Not null, default 0; how many times parsing was claimed |
| last_attempt_at | timestamptz | 0002. Null until the first claim |

Statuses: `pending` waiting to be parsed; `parsed` done; `llm` LLM draft waiting in review; `review` regex draft waiting in review (possible duplicate); `failed` nothing usable, waiting in review; `duplicate` you chose Keep one; `discarded` you discarded the draft. The raw message is never deleted by the app.

Parsing is claimed through two functions (0002), so exactly one worker parses each message. Both are single atomic `UPDATE ... RETURNING` statements, `security invoker`, and not executable by `anon` or `authenticated` (the backend runs them over its direct connection):

- `claim_raw_message(p_id uuid)`: claims one `pending` message with fewer than 3 attempts whose last attempt is null or over 10 minutes old. Sets `last_attempt_at = now()` and adds 1 to `parse_attempts`. Returns the row, or nothing if someone else holds it.
- `claim_stale_raw_messages(p_limit int default 20)`: for the retry sweeper (the backend calls it with `p_limit = 1`, one row at a time; see `docs/api.md` section 4). First sets `failed` on pending messages with 3 attempts, then claims up to `p_limit` pending messages whose last attempt (or arrival) is over 10 minutes old.

### transactions
One row per spending or income event.

| Column | Type | Rules |
| --- | --- | --- |
| raw_message_id | uuid | null (manual rows have none); FK `raw_messages.id` on delete set null |
| account_id | uuid | not null; FK `accounts.id` on delete restrict |
| category_id | uuid | null until categorized; FK `categories.id` on delete restrict |
| amount_idr | bigint | not null; check `amount_idr > 0` |
| direction | text | not null; check in (`debit`, `credit`) |
| merchant | text | null |
| occurred_at | timestamptz | not null |
| status | text | not null, default `confirmed`; check in (`confirmed`, `review`) |
| source | text | not null; check in (`regex`, `llm`, `manual`) |
| is_transfer | boolean | not null, default false |
| note | text | null |
| updated_at | timestamptz | not null, default now(); kept current by a trigger |
| transfer_peer_id | uuid | 0002. Null; the other side of a transfer, FK `transactions.id` on delete set null. Both sides point at each other |
| transfer_fee_for_id | uuid | 0002. Null; set on a fee row, pointing at the transfer's debit side. FK `transactions.id` on delete cascade |

Transfers and fees: when a linked transfer's debit is larger than its credit (BCA sends 202.500, GoPay receives 200.000), the API adds a fee row for the difference: a debit on the debit side's account, category Fees, not a transfer. Fee rows count toward spending (category and month totals) but are excluded from account-level totals, since the debit side already includes the fee.

### merchant_rules
Keyword rules for auto-categorizing.

| Column | Type | Rules |
| --- | --- | --- |
| category_id | uuid | not null; FK `categories.id` on delete cascade |
| pattern | text | not null; case-insensitive substring of the merchant |
| created_from | text | not null; check in (`manual`, `edit`) |

Unique: `(user_id, pattern)`.

### llm_requests
Audit log of exactly what the LLM saw. The placeholder map is never stored.

| Column | Type | Rules |
| --- | --- | --- |
| raw_message_id | uuid | not null; FK `raw_messages.id` on delete cascade |
| provider | text | not null (for example `cloudflare`) |
| model | text | not null |
| masked_text | text | not null |
| response_json | jsonb | null when the call was blocked or failed |
| mask_check | text | not null; check in (`passed`, `blocked`) |

### model_runs (Insights, P2)
Model versions and evaluation results.

| Column | Type | Rules |
| --- | --- | --- |
| model_name | text | not null |
| version | text | not null |
| trained_at | timestamptz | not null |
| train_rows | int | not null |
| metrics_json | jsonb | not null, default `{}` |

### insights (Insights, P2)
What the Insights screen shows, plus feedback.

| Column | Type | Rules |
| --- | --- | --- |
| model_run_id | uuid | not null; FK `model_runs.id` on delete cascade |
| transaction_id | uuid | null; for alerts about one transaction; FK `transactions.id` on delete set null |
| type | text | not null; check in (`forecast`, `anomaly`, `recurring`, `pattern`, `budget`) |
| period | daterange | null |
| payload_json | jsonb | not null, default `{}` |
| reason_text | text | not null; the plain-language reason shown to the user |
| status | text | not null, default `new`; check in (`new`, `useful`, `dismissed`) |

## Indexes

| Index | Serves |
| --- | --- |
| `transactions (user_id, occurred_at desc)` | Activity list, newest first |
| `transactions (user_id, category_id, occurred_at)` | Home: spending by category this month |
| `transactions (user_id, account_id, amount_idr, occurred_at)` | Duplicate check (F4) |
| `raw_messages (user_id, received_at desc) where parse_status in ('review', 'llm', 'failed')` | Review queue |
| `budgets (user_id, month)` | Home: budgets for this month |
| `insights (user_id, status, created_at desc)` | Insights screen |
| `raw_messages ((coalesce(last_attempt_at, created_at))) where parse_status = 'pending'` | Retry sweeper (0002) |

Postgres does not index foreign keys on its own: also index every FK column not covered above (including `transfer_peer_id` and `transfer_fee_for_id` from 0002).

## Row-level security

- `alter table ... enable row level security` on all ten tables.
- Four policies per table (select, insert, update, delete), each `using (user_id = auth.uid())`, and `with check (user_id = auth.uid())` on insert and update.
- The FastAPI backend connects directly as the `postgres` role (`DATABASE_URL`, through Supabase's transaction pooler, port 6543), which bypasses row-level security. It must therefore set `user_id` explicitly on every insert, from the `OWNER_USER_ID` setting in `.env`. The iOS Shortcut never talks to Supabase directly.

## Seed data (`supabase/seed.sql`)

Seed rows need your Supabase Auth user id. It is one `owner_id` variable at the top of the file's DO block (not a psql `:owner_id` variable, which the Supabase SQL editor cannot run), with a comment saying where to find the id.

- Categories: Food & drinks, Groceries, Transport, Shopping, Bills, Others, Fees (for transfer fees).
- Budgets for the current month (sample values from the design): Food & drinks 1.800.000, Shopping 1.000.000, Bills 1.200.000, Transport 1.000.000, Others 1.000.000. Groceries has no budget yet.
- Accounts: Cash (`cash`), BCA (`bank`), GoPay (`ewallet`), OVO (`ewallet`).
