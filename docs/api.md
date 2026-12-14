# API

The contract between the PWA, the iOS Shortcuts and the FastAPI backend. The schema behind it is `docs/data-model.md`; the screens it serves are in `docs/design/stitch/`. Section 13 maps every screen element to an endpoint.

| Area | Endpoints |
| --- | --- |
| Health | `GET /health`, `GET /health/db` |
| Ingest | `POST /ingest` |
| Transactions | `GET /transactions`, `GET/PATCH/DELETE /transactions/{id}`, `POST /transactions`, `POST /transactions/transfer`, `DELETE /transactions/{id}/transfer` |
| Review | `GET /review`, `POST /review/{id}/confirm`, `/discard`, `/keep-one`, `/keep-both`, `POST /sweep` |
| Cron | `GET /cron/sweep` (Vercel Cron only) |
| Setup | `/categories`, `/categories/suggest`, `/merchant-rules`, `/accounts`, `/budgets` |
| Dashboard | `GET /dashboard` |
| Export | `GET /export/transactions.csv` |
| Insights (P2) | `GET /insights`, `PATCH /insights/{id}` |

## 1. Conventions

- **Base URL**: `VITE_API_BASE_URL` (local: `http://localhost:8000`). Paths below are relative to it. No version prefix: there is one client and it ships with the backend.
- **Format**: JSON in and out, UTF-8. The CSV export is the only exception.
- **Money**: `amount_idr` is an integer of whole rupiah, always greater than 0. `direction` is `"debit"` (money out) or `"credit"` (money in) and carries the sign. Totals such as `spent_idr` are integers of 0 or more. Never floats, never negative numbers. The PWA formats them as `Rp 4.312.500`.
- **Ids**: uuid strings.
- **Timestamps**: ISO 8601 with an offset. Responses always use Jakarta time (`+07:00`). Requests may use any offset; a timestamp without one is rejected (422).
- **Dates and months**: dates are `YYYY-MM-DD`, months are `YYYY-MM`. A month runs from its first to its last day in Asia/Jakarta. Where `month` is optional it defaults to the current Jakarta month.
- **Embedded objects**: transactions embed `account` and `category` (id, name), so lists need no extra lookups.
- **Pagination**: list endpoints that can grow take `limit` (default 50, max 200) and `cursor`. The response has `next_cursor`, which is `null` on the last page. A cursor is opaque: pass it back unchanged. (Inside it is the last row's `occurred_at` and `id`, base64 encoded, for keyset paging, so new rows never shift a page. A cursor the server did not make is 400.)
- **Source labels**: the UI shows `source` as `regex` "Auto", `llm` "LLM", `manual` "Manual".

### Errors

Every error has the same shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "amount_idr must be greater than 0",
    "details": [{"field": "amount_idr", "message": "must be greater than 0"}]
  }
}
```

`details` appears only on `validation_error`.

| Status | `code` | When |
| --- | --- | --- |
| 400 | `bad_request` | Malformed JSON, bad cursor |
| 401 | `unauthorized` | Missing or invalid session token or ingest token |
| 403 | `forbidden` | Valid session, but not the owner |
| 404 | `not_found` | No such row (or it belongs to someone else) |
| 409 | `conflict` | Name taken, row in use, review item already resolved, row already in a transfer |
| 413 | `payload_too_large` | `/ingest` body over 64 KB |
| 422 | `validation_error` | Field values break a rule |
| 429 | `rate_limited` | `/ingest` over 30 requests per minute; see `Retry-After` |
| 500 | `internal_error` | Bug. The raw message is already saved, so nothing is lost |
| 503 | `auth_unavailable` | `auth_server` mode only: the Supabase login service could not be reached |

## 2. Auth

**Login** happens in the PWA with supabase-js (`signInWithPassword` or a magic link). The API has no login endpoint. supabase-js keeps the session and refreshes the access token.

**Every endpoint except `/health`, `/health/db`, `/ingest` and `/cron/sweep`** needs:

```
Authorization: Bearer <Supabase access token>
```

The backend checks the token in one of two ways, set by `SUPABASE_JWT_VERIFY` in `.env`. This follows Supabase's current JWT docs (guides/auth/jwts and guides/auth/signing-keys).

| Mode | For | How |
| --- | --- | --- |
| `jwks` (default) | Projects on asymmetric signing keys (ES256 or RS256), which Supabase recommends | Verify the signature locally with the public keys from `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` |
| `auth_server` | Projects still on the legacy shared JWT secret (HS256), which Supabase no longer recommends | Call `GET {SUPABASE_URL}/auth/v1/user` with headers `apikey: <publishable key>` and the same `Authorization` header; 200 means valid |

To see which one your project uses: open the JWKS URL. If it returns no keys, the project is on the shared secret, so use `auth_server`.

`jwks` mode details:

- The allowed algorithms come from config (`ES256`, `RS256`). The token's own `alg` header is never trusted to pick one. This blocks the attack where a forged token claims a weaker algorithm.
- The key is picked by the token's `kid`. Keys are cached for at most 10 minutes (Supabase's guidance, so revoked keys stop working). An unknown `kid` triggers one refetch, then 401.

`auth_server` mode details: a token that passed is cached in memory for 60 seconds (never past its `exp`), so a screen that makes several calls costs one round trip.

**Claims checked in both modes:**

| Claim | Must be |
| --- | --- |
| `iss` | `{SUPABASE_URL}/auth/v1` |
| `aud` | `"authenticated"` |
| `exp` | In the future (30 s leeway for clock skew) |
| `role` | `"authenticated"` |
| `sub` | `OWNER_USER_ID`; anything else is 403 |

Library: PyJWT with `cryptography` (`PyJWKClient` for the key set). Neither is in the stack yet, so step 5 (the first step with login) asks before adding them.

**`/ingest`** uses a shared secret instead, sent by the Shortcuts:

```
X-Ingest-Token: <INGEST_TOKEN from .env>
```

It is compared in constant time (`hmac.compare_digest`). Rotating it means changing `.env` and the Shortcuts; no code change.

**`/cron/sweep`** is called only by Vercel Cron, which sends:

```
Authorization: Bearer <CRON_SECRET>
```

Also compared in constant time. If `CRON_SECRET` is not set, the endpoint always answers 401. Vercel reads `CRON_SECRET` when it builds, so changing it needs a redeploy.

**CORS**: the backend allows only the PWA's origin (set in config in step 3).

## 3. Health

### `GET /health`

No auth, no database call (answers fast, even right after a free-tier cold start).

```json
{"status": "ok"}
```

### `GET /health/db`

No auth. Runs `select 1` through the connection pool (waits at most 5 s for a connection), to check the database connection after a deploy.

- `200 {"status": "ok"}`
- `503 {"status": "error"}`

Nothing else, on purpose: anyone can call it, so it never returns error details (the log keeps only the exception type). This and `/health` are the only endpoints that do not use the error shape of section 1.

## 4. Ingest

### `POST /ingest`

Called by the iOS Shortcuts for every receipt email or SMS (F1 to F3), and later by the Back Tap screenshot flow (F11).

**Headers**: `X-Ingest-Token`, `Content-Type: application/json`.

**Body**

| Field | Type | Rules |
| --- | --- | --- |
| `source` | string | Required. `email`, `sms`, `screenshot` or `manual` |
| `sender` | string | Required for `email` and `sms` (address or SMS sender ID). Optional otherwise |
| `subject` | string | Optional (email only) |
| `body` | string | Required, not empty |
| `received_at` | timestamp | Optional; defaults to the server's time on arrival |

```json
{
  "source": "email",
  "sender": "bca@example.com",
  "subject": "Notifikasi Transaksi",
  "body": "Pembayaran Rp 189.000 ke SHOPEE ID berhasil dari rek 1234567890. Saldo Rp 4.120.500. Ref 88812345",
  "received_at": "2026-12-12T10:22:00+07:00"
}
```

**Checks, in this order**

1. **Rate limit**: at most 30 requests per minute (one counter, not per sender or IP). Over the limit: 429 with `Retry-After` in seconds. The counter lives in memory, and on Vercel every function instance has its own: with several instances running the real limit is higher, and a cold start resets it. The token is the real guard; the limit only slows down a flood. A database-backed counter can replace it if that is ever not enough.
2. **Size**: a body over 64 KB (65 536 bytes): 413.
3. **Token**: missing or wrong `X-Ingest-Token`: 401.
4. **Validation**: 422.

Limits run before the token check, so someone guessing tokens is slowed down too.

**What happens next**

1. **Replay check**: the same `sender` with a byte-identical `body` saved in the last 10 minutes is a Shortcut retry. Nothing new is saved; the response is `200` with the original message's current result and `"replay": true`.
2. **Save first**: the raw message is inserted with `parse_status = "pending"`, before any parsing (a parser bug never loses data). `parser_id` is set from `parsers.sender_match`. Matching `sender_match` is described in `docs/data-model.md` (accounts).
3. **Claim**: the backend calls `claim_raw_message(id)` and parses only if it gets the row back. This and the retry sweeper (below) make sure exactly one worker parses each message. `claim_raw_message` is used by POST /ingest only; the LLM step in the same request continues that claim and never claims again. The sweeper uses `claim_stale_raw_messages`.

Everything below runs inside the request: on Vercel nothing may run after the response is sent, because the instance can be frozen at that moment. The response is sent only once the new message has its final status for this attempt.
4. **Regex parser** for the sender, if one exists and returns at least one transaction:
   - The account comes from `accounts.sender_match`, the category from merchant rules.
   - **Possible duplicate check** for each parsed transaction (F4): is there already a transaction with the same `amount_idr` whose `occurred_at` is within 2 minutes, and that came either from the same sender (with a different body) or is on the same account (for example the BCA email and the BCA SMS for one payment)?
     - No: saved as `confirmed`, message `parsed`. Response `201`.
     - Yes: saved as a `review` draft, message `review`. It shows in the review queue as a possible duplicate. Response `201` with `"status": "review"`. Nothing is ever dropped automatically: only you choose Keep one.
5. **No regex match**: the LLM step runs inline:
   - `LLM_ENABLED=false`, or no account matches the sender: message `failed` (it shows in review, where you fill in the fields). Nothing is sent.
   - Mask the text. If the fail-closed check finds a surviving run of 4 or more digits or a known personal value, log an `llm_requests` row with `mask_check = "blocked"` and no response, and set the message to `failed`. Nothing is sent.
   - Otherwise send the masked text (subject and body) to the LLM provider (Cloudflare Workers AI, see `LLM_*` in `.env.example`) with a short timeout (about 8 s: connect 2, write 1, read 5), log the request and response, swap the real values back in, and save the result as `review` drafts with `source = "llm"`, the account from the sender and the category from merchant rules. Message status: `llm`.
   - Timeout, network error, HTTP 429 (including Cloudflare's daily free limit, error code 3036, which resets at 00:00 UTC) or 5xx, any other error answer (such as "JSON Mode couldn't be met"), or output that does not fit the contract below: log the `llm_requests` row (with the model's answer, if there was one) and **leave the message `pending`**. Its attempt is used, so the sweeper retries it after 10 minutes; after 3 attempts it becomes `failed`.
   - A valid answer with no transactions (`{"transactions": []}`, for example a promotion or a one-time code): log it, message `failed`.
   - An LLM draft is never `confirmed` on its own.

**LLM contract.** Any OpenAI-compatible chat completions API: `POST {LLM_BASE_URL}/chat/completions` with `Authorization: Bearer {LLM_API_KEY}`, model `LLM_MODEL`, temperature 0. With `LLM_JSON_MODE=off` (the default) it relies on the prompt alone; with `json_object`, for providers where it is known to work, the request adds `response_format: {"type": "json_object"}`. Cloudflare's JSON mode garbled this model's answer in testing, so with a Cloudflare `LLM_BASE_URL` the backend refuses to start if `json_object` is set (a ```` ```json ```` fence around the answer is tolerated). Either way the answer is checked against the table below. `llm_requests.provider` is `cloudflare` for `api.cloudflare.com`, otherwise the API host. The system prompt (`backend/app/llm.py`) asks for exactly:

```json
{"transactions": [{"amount": "[AMOUNT_1]", "direction": "debit", "merchant": "SHOPEE ID", "occurred_at": "2026-12-12T10:22"}]}
```

| Field | Rule |
| --- | --- |
| `transactions` | At most 10 items |
| `amount` | Exactly one `[AMOUNT_n]` from this message's map, never a `[BALANCE_n]`. Its real value is read as whole rupiah in either number format (`Rp 50.000,00`, `IDR 50,000.00`): when both `.` and `,` appear the last one is the decimal mark, a separator followed by exactly 3 digits groups thousands, and decimals round to the nearest rupiah. Must be more than 0 |
| `direction` | `debit` or `credit` |
| `merchant` | Text or `null`; placeholders in it (for example `[NAME_1]` for a transfer recipient) are swapped back; an unknown placeholder breaks the contract; cut at 200 characters |
| `occurred_at` | `YYYY-MM-DDTHH:MM`, `YYYY-MM-DD` or `null`, read as Jakarta time. Missing, unreadable, more than 31 days before or 1 day after arrival: `received_at` is used. A date alone on the arrival day keeps the arrival time |
6. **Opportunistic sweep**: only now, with the new message done, the request runs the sweep helper (below) for at most 1 row, with what is left of a 20 s request budget. A stuck old message never delays the new one or the Shortcut's reply.

**Retry sweeper.** A message can stay `pending` when the LLM call failed or the function was stopped mid-parse. There is no always-on process on Vercel, so one helper, `sweep_stale(max_rows, budget_s)`, runs from three places:

| Caller | Rows | Budget |
| --- | --- | --- |
| `POST /ingest`, after the new message (step 6) | 1 | What is left of 20 s |
| `POST /sweep`, called in the background by the Review screen | 3 | 30 s |
| `GET /cron/sweep`, Vercel Cron once a day | 20 | 45 s |

The helper:

1. claims **one** row with `claim_stale_raw_messages(1)`, which first sets `failed` on pending messages that already used 3 attempts (they show in review), then claims the oldest pending message whose last attempt (or arrival, if never attempted) is more than 10 minutes old, adding one to `parse_attempts`;
2. parses it exactly as `/ingest` steps 4 and 5 would;
3. claims the next row only if the row cap allows it **and** at least the LLM timeout plus 2 s (10 s) is left in the budget. This rule is inside the helper, so every caller follows it. A row is never claimed unless there is time to finish it, since a claim uses up one of the 3 attempts.

Errors in the sweep are caught and logged without any message text; a sweep never fails the request that runs it. The helper returns the number of rows it processed.

Both claim functions are single atomic `UPDATE ... RETURNING` statements, so two sweeps (or a sweep and `/ingest`) can never parse the same message twice. Only the backend can run them (execute is revoked from `anon` and `authenticated`); it calls them with plain SQL over its own connection, for example `select * from claim_raw_message(%s)`.

**Responses**

`201` parsed:

```json
{
  "raw_message_id": "6f1c2b9e-1d0a-4c55-9a51-0d6c7e3b2a10",
  "status": "parsed",
  "replay": false,
  "transactions": [
    {
      "id": "b3a8f0c2-5e7d-4a91-8c3b-2f6e9d1a7c45",
      "amount_idr": 189000,
      "direction": "debit",
      "merchant": "Shopee",
      "occurred_at": "2026-12-12T10:22:00+07:00",
      "status": "confirmed"
    }
  ]
}
```

`201` possible duplicate: the same shape with `"status": "review"` and the draft's `"status": "review"`.

`201` LLM drafts: the same shape with `"status": "llm"` and drafts with `"status": "review"`, `"source": "llm"`.

`202` saved, nothing created: `"status": "failed"` (it waits in review) or `"status": "pending"` (the LLM call failed; the sweeper retries it):

```json
{
  "raw_message_id": "6f1c2b9e-1d0a-4c55-9a51-0d6c7e3b2a10",
  "status": "pending",
  "replay": false,
  "transactions": []
}
```

`200` replay: the original `raw_message_id`, its current `status` and transactions, and `"replay": true`.

**Errors**: 401, 413, 422, 429 (see section 1).

**What the Shortcut does with the response**: any 2xx is success. On 429 wait `Retry-After` seconds and retry once. On a timeout or 5xx retry once (the replay check makes that safe). If the retry fails too, save the text to a note for manual entry.

### `GET /cron/sweep`

The daily safety net for the retry sweeper, called only by Vercel Cron (`crons` in `backend/vercel.json`, schedule `0 20 * * *`: 20:00 UTC, 03:00 in Jakarta; Hobby may fire it any time within that hour). Vercel Cron sends a GET and does not follow redirects.

**Headers**: `Authorization: Bearer <CRON_SECRET>` (section 2). Anything else: 401.

Runs `sweep_stale` with 20 rows and a 45 s budget. Response `200`:

```json
{"processed": 2}
```

## 5. Transactions

Only `confirmed` rows appear here. Drafts (`status = "review"`) live in the review queue (section 7), and these endpoints answer 404 for them.

### The transaction object

```json
{
  "id": "b3a8f0c2-5e7d-4a91-8c3b-2f6e9d1a7c45",
  "amount_idr": 68000,
  "direction": "debit",
  "merchant": "GrabFood",
  "occurred_at": "2026-12-12T12:41:00+07:00",
  "account": {"id": "1c9e6d2a-3b4f-4e8a-9d7c-5a2b1e0f3c68", "name": "GoPay", "type": "ewallet"},
  "category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"},
  "status": "confirmed",
  "source": "regex",
  "is_transfer": false,
  "transfer_peer_id": null,
  "transfer_fee_for_id": null,
  "note": null,
  "raw_message_id": "6f1c2b9e-1d0a-4c55-9a51-0d6c7e3b2a10",
  "created_at": "2026-12-12T12:41:20+07:00",
  "updated_at": "2026-12-12T12:41:20+07:00"
}
```

`category` is `null` when uncategorized. `raw_message_id` is `null` for manual rows.

### `GET /transactions`

The Activity list, newest first (F12).

| Query | Meaning |
| --- | --- |
| `month` | `YYYY-MM`, default this month |
| `account_id` | Only this account (a transfer pair matches if either side does) |
| `category_id` | Only this category |
| `q` | Case-insensitive search across merchant, note, category name, account name and source label ("Auto", "LLM", "Manual"). The PWA calls it as you type (debounced) |
| `limit`, `cursor` | Pagination |

Each item has a `kind`:

- `"transaction"`: the transaction object plus `"kind": "transaction"`.
- `"transfer"`: a linked transfer pair shown as one row ("BCA to GoPay, Rp 200.000, Not counted"). Its `amount_idr` is what arrived (the credit side). `fee_idr` is the fee row's amount, or 0. The credit side does not appear separately. A transfer marked with only one side stays a `"transaction"` item with `is_transfer: true`.

`day_totals` covers every Jakarta date that appears in `items`. Each total counts all matching rows of that day, not just this page, so day headers stay right across pages. `spent_idr` counts confirmed debits that are not transfers (fee rows included); `income_idr` the same for credits.

```json
{
  "items": [
    {
      "kind": "transaction",
      "id": "b3a8f0c2-5e7d-4a91-8c3b-2f6e9d1a7c45",
      "amount_idr": 68000,
      "direction": "debit",
      "merchant": "GrabFood",
      "occurred_at": "2026-12-12T12:41:00+07:00",
      "account": {"id": "1c9e6d2a-3b4f-4e8a-9d7c-5a2b1e0f3c68", "name": "GoPay", "type": "ewallet"},
      "category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"},
      "status": "confirmed",
      "source": "regex",
      "is_transfer": false,
      "transfer_peer_id": null,
      "transfer_fee_for_id": null,
      "note": null,
      "raw_message_id": "6f1c2b9e-1d0a-4c55-9a51-0d6c7e3b2a10",
      "created_at": "2026-12-12T12:41:20+07:00",
      "updated_at": "2026-12-12T12:41:20+07:00"
    },
    {
      "kind": "transfer",
      "id": "e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62",
      "debit_id": "e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62",
      "credit_id": "a2c4e6f8-1b3d-4f5a-9c7e-0d2b4f6a8c13",
      "from_account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"},
      "to_account": {"id": "1c9e6d2a-3b4f-4e8a-9d7c-5a2b1e0f3c68", "name": "GoPay", "type": "ewallet"},
      "amount_idr": 200000,
      "fee_idr": 0,
      "occurred_at": "2026-12-12T09:15:00+07:00"
    }
  ],
  "day_totals": [
    {"date": "2026-12-12", "spent_idr": 110300, "income_idr": 0},
    {"date": "2026-12-11", "spent_idr": 708500, "income_idr": 0}
  ],
  "next_cursor": "eyJvIjoiMjAyNi0xMi0xMVQwODo1MDowMCswNzowMCJ9"
}
```

### `GET /transactions/{id}`

The transaction object, plus `transfer_peer` (the other side, or `null`) and `fee` (the fee row, or `null`). 404 if missing or a review draft.

### `POST /transactions`

Manual add (F13). Expense is `"debit"`, Income is `"credit"`.

| Field | Type | Rules |
| --- | --- | --- |
| `amount_idr` | integer | Required, more than 0 |
| `direction` | string | Required, `debit` or `credit` |
| `account_id` | uuid | Required |
| `merchant` | string | Optional |
| `category_id` | uuid | Optional. If left out and a merchant rule matches, the rule's category is used |
| `occurred_at` | timestamp | Optional, defaults to now. The Add screen sends today's date at the current time |
| `note` | string | Optional |
| `save_rule` | boolean | Optional, default false. With a merchant and a category, saves the rule behind "Next time, Kopi Kenangan is filed under Food & drinks automatically." |

```json
{
  "amount_idr": 28000,
  "direction": "debit",
  "account_id": "5b7d9f1a-2c4e-4a6b-8d0f-1e3a5c7e9b46",
  "merchant": "Kopi Kenangan",
  "category_id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81",
  "occurred_at": "2026-12-12T08:05:00+07:00",
  "note": null,
  "save_rule": true
}
```

Saved with `source = "manual"`, `status = "confirmed"`. **Saving a rule**: the pattern is the merchant, trimmed and lowercased. An existing rule with the same pattern gets the new category (`created_from = "manual"` here, `"edit"` from PATCH and review).

Response `201`: the transaction object plus `rule_saved`:

```json
{
  "transaction": {"id": "c8e0a2b4-6d8f-4b1c-9e3a-5f7b9d1c3e57", "amount_idr": 28000, "direction": "debit", "merchant": "Kopi Kenangan"},
  "rule_saved": {"id": "d9f1b3c5-7e9a-4c2d-8f4b-6a8c0e2d4f68", "pattern": "kopi kenangan", "category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"}}
}
```

(`transaction` is the full object; shortened here.) `rule_saved` is `null` when no rule was saved.

**Errors**: 404 unknown account or category, 422.

### `PATCH /transactions/{id}`

Edit (F12). Send only the fields to change: `amount_idr`, `direction`, `merchant`, `category_id`, `account_id`, `occurred_at`, `note`, plus `save_rule` (F15: when the category changes, also save the merchant rule).

```json
{"category_id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "save_rule": true}
```

Response `200`: `{"transaction": {...}, "rule_saved": {...} | null}`.

**Errors**: 404; 422; 409 `in_transfer` when changing `amount_idr`, `direction` or `account_id` of a row in a linked transfer (unlink it first, so the fee stays right).

### `DELETE /transactions/{id}`

Response `204`. If the row is part of a transfer, the transfer is undone first (as `DELETE /transactions/{id}/transfer`), then the row is deleted. The raw message stays.

### `POST /transactions/transfer`

Mark rows as an internal transfer, so they don't count as spending (F14).

```json
{"transaction_ids": ["e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62", "a2c4e6f8-1b3d-4f5a-9c7e-0d2b4f6a8c13"]}
```

- **One id**: the row gets `is_transfer = true` (for example a top-up whose other side never arrived as a receipt).
- **Two ids**: one debit and one credit, on different accounts. Both get `is_transfer = true` and point at each other through `transfer_peer_id`.
- **Fee**: if the debit is larger than the credit (BCA sends 202.500, GoPay receives 200.000), the backend creates a fee row for the difference:
  - debit, on the debit side's account, category "Fees" (created if missing), merchant "Transfer fee";
  - `occurred_at` of the debit side, `source = "manual"`, `confirmed`;
  - `transfer_fee_for_id` = the debit side's id.

  The fee row is not a transfer, so it counts as spending. It is left out of account-level totals, because the debit side already includes it.

Response `200`:

```json
{
  "transactions": [
    {"id": "e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62", "amount_idr": 202500, "direction": "debit", "is_transfer": true, "transfer_peer_id": "a2c4e6f8-1b3d-4f5a-9c7e-0d2b4f6a8c13"},
    {"id": "a2c4e6f8-1b3d-4f5a-9c7e-0d2b4f6a8c13", "amount_idr": 200000, "direction": "credit", "is_transfer": true, "transfer_peer_id": "e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62"}
  ],
  "fee": {"id": "f0a2c4e6-8b0d-4e2f-9a4c-6e8a0c2e4a79", "amount_idr": 2500, "direction": "debit", "merchant": "Transfer fee", "transfer_fee_for_id": "e4b7c1d9-2a3f-4b6e-8c5d-1f0a9e8d7c62"}
}
```

(Full objects in practice; shortened here.) `fee` is `null` when the amounts match.

**Errors**: 404; 409 `already_transfer` if a row is already a transfer; 422 `transfer_amount_mismatch` if the credit is larger than the debit; 422 if two rows have the same direction or the same account.

### `DELETE /transactions/{id}/transfer`

Undo a transfer. `{id}` may be either side. Clears `is_transfer` and `transfer_peer_id` on both sides and deletes the fee row. Response `200`: `{"transactions": [...]}`. 404 if the row is not a transfer.

## 6. Category suggestion

### `GET /categories/suggest?merchant=Kopi%20Kenangan`

For the Add screen: picks the category as you type the merchant, and decides whether to show the "Next time..." hint. The longest rule pattern that is a case-insensitive substring of the merchant wins.

```json
{
  "merchant": "Kopi Kenangan",
  "rule": {"id": "d9f1b3c5-7e9a-4c2d-8f4b-6a8c0e2d4f68", "pattern": "kopi kenangan"},
  "category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"}
}
```

`rule` and `category` are `null` when nothing matches. The PWA shows the hint (and sends `save_rule: true`) when a category is picked and no rule exists, or the rule points to a different category.

## 7. Review queue

One item per raw message whose `parse_status` is `review`, `llm` or `failed` (the review queue index), newest first. Nothing in the queue counts toward totals until confirmed.

### `GET /review`

| `kind` | When | Card in the design |
| --- | --- | --- |
| `llm_draft` | Message status `llm` | "Drafted by the LLM", with "What the LLM saw" |
| `possible_duplicate` | Message status `review` | "Possible duplicate", with Keep one and Keep both |
| `failed` | Message status `failed` | Fields to fill in, with the original text |

An `llm_draft` can also have `duplicate_of` set; the card then shows both.

```json
{
  "counts": {"total": 3, "llm_drafts": 2, "possible_duplicates": 1, "failed": 0},
  "items": [
    {
      "id": "6f1c2b9e-1d0a-4c55-9a51-0d6c7e3b2a10",
      "kind": "llm_draft",
      "source": "email",
      "sender": "bca@example.com",
      "account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"},
      "received_at": "2026-12-12T10:22:00+07:00",
      "drafts": [
        {
          "id": "b3a8f0c2-5e7d-4a91-8c3b-2f6e9d1a7c45",
          "amount_idr": 189000,
          "direction": "debit",
          "merchant": "Shopee",
          "category": {"id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92", "name": "Shopping"},
          "account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"},
          "occurred_at": "2026-12-12T10:22:00+07:00",
          "status": "review",
          "source": "llm"
        }
      ],
      "llm": {
        "provider": "cloudflare",
        "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        "mask_check": "passed",
        "masked_text": "Pembayaran [AMOUNT_1] ke SHOPEE ID berhasil dari rek [ACCOUNT_1]. Saldo [BALANCE_1]. Ref [REF_1]",
        "masked_count": 4
      },
      "duplicate_of": null,
      "body": null,
      "failure_reason": null
    },
    {
      "id": "7a2d4f6b-8c0e-4a1b-9d3f-5e7a9c1b3d58",
      "kind": "possible_duplicate",
      "source": "sms",
      "sender": "BCA",
      "account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"},
      "received_at": "2026-12-11T19:03:40+07:00",
      "drafts": [
        {
          "id": "c1e3a5c7-9e1b-4d3f-8a5c-7e9b1d3f5a60",
          "amount_idr": 245000,
          "direction": "debit",
          "merchant": "Tokopedia",
          "category": {"id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92", "name": "Shopping"},
          "account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"},
          "occurred_at": "2026-12-11T19:03:00+07:00",
          "status": "review",
          "source": "regex"
        }
      ],
      "llm": null,
      "duplicate_of": {
        "transaction": {"id": "d2f4b6d8-0a2c-4e4a-9b6d-8f0c2e4a6b71", "amount_idr": 245000, "merchant": "Tokopedia", "occurred_at": "2026-12-11T19:03:00+07:00"},
        "source": "email",
        "same_sender": false,
        "seconds_apart": 40
      },
      "body": null,
      "failure_reason": null
    }
  ]
}
```

Fields worth explaining:

- `account`: the account matched from the sender (`null` if none). Gives "From a BCA email at 10:22".
- `llm`: the latest `llm_requests` row for the message, or `null`. `masked_text` is exactly what the LLM received (the PWA highlights the `[TYPE_N]` placeholders). `masked_count` is the number of distinct placeholders ("with 4 values masked"). The placeholder map is never stored, so it is never returned.
- `duplicate_of`: computed when read, with the same rule as `/ingest` step 4. `source` is the existing transaction's raw message source (`"manual"` if it has none). `seconds_apart` is the gap between the two `occurred_at` values, or between the two messages' `received_at` when both are present.
- `body`: the original text, for `failed` items only, so you can fill the fields in yourself. It goes only to you, over your authenticated session; it never goes to the LLM.
- `failure_reason` (for `failed` only, worked out when read; the first that applies wins):
  - `mask_blocked`: the fail-closed check stopped it;
  - `retries_exhausted`: 3 attempts used;
  - `llm_failed`: the call was made but returned nothing usable;
  - `not_parsed`: anything else.

The queue stays small, so it is not paginated (capped at 100 items).

### `POST /review/{id}/confirm`

Confirm with your edits. `{id}` is the review item (raw message) id.

```json
{
  "transactions": [
    {
      "id": "b3a8f0c2-5e7d-4a91-8c3b-2f6e9d1a7c45",
      "amount_idr": 189000,
      "direction": "debit",
      "merchant": "Shopee",
      "category_id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92",
      "account_id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24",
      "occurred_at": "2026-12-12T10:22:00+07:00",
      "note": null
    }
  ],
  "save_rule": false
}
```

- Entries with an `id` update that draft and set it `confirmed`. Drafts left out of the list are deleted.
- Entries without an `id` create new rows (how you fill in a `failed` item), with `source = "manual"` and `raw_message_id` set to this message.
- At least one entry is required (to drop everything, use discard).
- The message becomes `parsed`. `save_rule` saves a merchant rule for each confirmed row that has a merchant and a category.

Response `200`: `{"transactions": [...], "rules_saved": [...]}`.

**Errors**: 404; 409 if the item is no longer in the queue; 422.

### `POST /review/{id}/discard`

Deletes the drafts. The raw message is kept, with status `discarded`. Response `200`: `{"id": "...", "status": "discarded"}`.

### `POST /review/{id}/keep-one`

For a possible duplicate: the new draft is deleted, the existing transaction stays, and the message becomes `duplicate`. Response `200`: `{"id": "...", "status": "duplicate"}`. 409 if the item has no `duplicate_of`.

### `POST /review/{id}/keep-both`

For a possible duplicate: the drafts are confirmed unchanged and the message becomes `parsed` (two coffees in a row are real). To change fields, use confirm instead. Response `200`: `{"transactions": [...]}`. 409 if the item has no `duplicate_of`.

### `POST /sweep`

Retries stale `pending` messages (the retry sweeper in section 4), with at most 3 rows and a 30 s budget. No body.

The Review screen calls it in the background right after `GET /review` has loaded, and fetches `GET /review` again if `processed` is more than 0. `GET /review` itself never sweeps: every GET is free of side effects.

Response `200`:

```json
{"processed": 1}
```

## 8. Categories, merchant rules and accounts

No design screen yet; the Home screen's settings button leads to them. All are small lists, not paginated. Until step 7 only the `GET` lists exist (step 5 needs them for the Add and Review screens); creating, editing and deleting come with the setup screens.

### Categories

Object: `{"id", "name", "parent_id", "created_at"}`. Listed in creation order (the seed order: Food & drinks, Groceries, Transport, Shopping, Bills, Others, Fees).

| Endpoint | Body | Response | Errors |
| --- | --- | --- | --- |
| `GET /categories` | | `200 {"items": [...]}` | |
| `POST /categories` | `{"name", "parent_id"?}` | `201` category | 409 `name_taken`, 422 |
| `PATCH /categories/{id}` | `{"name"?, "parent_id"?}` | `200` category | 404, 409 `name_taken`, 422 if the parent would make a loop |
| `DELETE /categories/{id}` | | `204` | 404, 409 `in_use` while transactions use it |

Deleting a category also deletes its budgets and merchant rules (cascade), and its subcategories lose their parent.

### Merchant rules

Object: `{"id", "pattern", "category": {"id", "name"}, "created_from", "created_at"}`. The pattern is stored trimmed and lowercased; it matches any merchant that contains it.

| Endpoint | Body | Response | Errors |
| --- | --- | --- | --- |
| `GET /merchant-rules` | | `200 {"items": [...]}` | |
| `POST /merchant-rules` | `{"pattern", "category_id"}` | `201` rule (`created_from = "manual"`) | 409 `pattern_taken`, 422 |
| `PATCH /merchant-rules/{id}` | `{"pattern"?, "category_id"?}` | `200` rule | 404, 409, 422 |
| `DELETE /merchant-rules/{id}` | | `204` | 404 |

Rules apply to new rows only; existing transactions are not recategorized.

### Accounts

Object: `{"id", "name", "type", "sender_match", "created_at"}`. `type` is `bank`, `ewallet`, `cash` or `card`. `sender_match` links incoming messages to the account.

| Endpoint | Body | Response | Errors |
| --- | --- | --- | --- |
| `GET /accounts` | | `200 {"items": [...]}` | |
| `POST /accounts` | `{"name", "type", "sender_match"?}` | `201` account | 409 `name_taken`, 422 |
| `PATCH /accounts/{id}` | any of the same fields | `200` account | 404, 409, 422 |
| `DELETE /accounts/{id}` | | `204` | 404, 409 `in_use` while transactions use it |

## 9. Budgets

One budget per category per month (F17).

**Carry forward**: when a month up to the current one has no budget rows, the first read (here or on the dashboard) copies the rows of the latest earlier month that has any. It runs once per month: the unique key `(user_id, category_id, month)` and `on conflict do nothing` stop doubles even if two reads race. Future months are never filled automatically; set them with `PUT`. If you delete every budget in the current month, the next read copies them again: to drop one category's budget, delete just that row.

This is the one write a `GET` does (here and on `GET /dashboard`), on purpose: it copies once, and the unique key with `on conflict do nothing` makes it idempotent and safe under concurrent reads. It is not a bug to "fix" by moving it to a `POST`: a month's budgets should simply be there when the month is first looked at.

### `GET /budgets?month=2026-12`

```json
{
  "month": "2026-12",
  "carried_forward_from": null,
  "total_idr": 6000000,
  "items": [
    {"id": "1a3c5e7a-9b1d-4f3a-8c5e-7a9b1d3f5c80", "category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"}, "amount_idr": 1800000},
    {"id": "2b4d6f8b-0c2e-4a4b-9d6f-8b0c2e4a6d91", "category": {"id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92", "name": "Shopping"}, "amount_idr": 1000000}
  ]
}
```

`carried_forward_from` is the source month (`"2026-11"`) on the read that copied, otherwise `null`.

### `PUT /budgets/{month}/{category_id}`

Set or change one budget, for example `PUT /budgets/2027-01/7d2e4f6a-...` with `{"amount_idr": 2000000}`. Response `200`: the budget row. 404 unknown category, 422.

### `DELETE /budgets/{month}/{category_id}`

Response `204`. 404 if there is no such budget.

## 10. Dashboard

### `GET /dashboard?month=2026-12`

Everything the Home screen shows, in one call (F18).

| Query | Meaning |
| --- | --- |
| `month` | Default this month |
| `recent_limit` | Number of recent transactions, default 10, max 50 |

How totals are counted:

| Total | Counts |
| --- | --- |
| `spent_idr`, `income_idr`, `by_category`, `daily` | Confirmed debits (or credits), transfers excluded, fee rows included |
| `by_account` | Every confirmed row on that account, transfer sides included, fee rows excluded (the debit side already includes the fee) |

```json
{
  "month": "2026-12",
  "days_in_month": 31,
  "days_left": 19,
  "spent_idr": 4312500,
  "income_idr": 0,
  "budget_total_idr": 6000000,
  "budget_used_pct": 72,
  "review": {"total": 3, "llm_drafts": 2, "possible_duplicates": 1, "failed": 0},
  "by_category": [
    {"category": {"id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "name": "Food & drinks"}, "spent_idr": 1420000, "budget_idr": 1800000, "used_pct": 79, "near_limit": false},
    {"category": {"id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92", "name": "Shopping"}, "spent_idr": 910000, "budget_idr": 1000000, "used_pct": 91, "near_limit": true},
    {"category": {"id": "9f4a6b8c-0d3e-4f5a-b7c9-1e2d4f6a8b03", "name": "Groceries"}, "spent_idr": 0, "budget_idr": null, "used_pct": null, "near_limit": false}
  ],
  "by_account": [
    {"account": {"id": "3e5a7c9b-0d2f-4a6c-8e1b-3d5f7a9c0e24", "name": "BCA", "type": "bank"}, "out_idr": 2657000, "in_idr": 0}
  ],
  "daily": [
    {"date": "2026-12-01", "spent_idr": 185000},
    {"date": "2026-12-02", "spent_idr": 92000}
  ],
  "recent": []
}
```

- `days_left`: days after today in the month (31 minus 12 is 19). 0 for past months, the whole month for future ones.
- `budget_used_pct`: `spent_idr / budget_total_idr` as a rounded whole percent (4.312.500 of 6.000.000 is 72). `null` with no budget.
- `by_category`: every category with spending or a budget this month, highest spending first. Spending with no category appears as `"category": null`. `near_limit` is true from 80% used (F17), shown in the attention colour.
- `daily`: one entry per day from the 1st to today (or the month's end), for the trend (F18).
- `recent`: up to `recent_limit` items in the same shape as `GET /transactions` items (Home shows the first 3).

## 11. CSV export

### `GET /export/transactions.csv`

All confirmed transactions in a date range (F21).

| Query | Meaning |
| --- | --- |
| `from`, `to` | `YYYY-MM-DD`, both inclusive, Jakarta dates. Default: this month |
| `account_id`, `category_id`, `q` | Same as `GET /transactions` |

**Response**:

- `200`, `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="transactions-2026-12-01-to-2026-12-31.csv"`.
- UTF-8 with a byte order mark, so Excel opens it correctly. One header row, quoting per RFC 4180.
- Every row is listed separately, both sides of a transfer included (`is_transfer` and `transfer_peer_id` show the link).

| Column | Example |
| --- | --- |
| `id` | `b3a8f0c2-...` |
| `occurred_at` | `2026-12-12T12:41:00+07:00` |
| `date` | `2026-12-12` |
| `merchant` | `GrabFood` |
| `category` | `Food & drinks` |
| `account` | `GoPay` |
| `account_type` | `ewallet` |
| `direction` | `debit` |
| `amount_idr` | `68000` (plain integer, no `Rp`, no separators) |
| `is_transfer` | `false` |
| `transfer_peer_id` | empty |
| `transfer_fee_for_id` | empty |
| `source` | `regex` |
| `note` | empty |

**Formula injection**: a cell whose first character is `=`, `+`, `-` or `@` (or a tab or carriage return, which OWASP lists too) gets a leading `'`. A spreadsheet then shows it as text instead of running it as a formula. A merchant name or note from a receipt is untrusted text. Amounts are never negative, so numbers are not affected.

**Downloading from the PWA**: a plain link cannot send the `Authorization` header. The PWA fetches the file with the header, then saves it from a Blob URL (on iPhone this opens the share sheet).

## 12. Insights (P2)

Built in step 8; specified now so the Insights screen is covered.

### `GET /insights?month=2026-12`

```json
{
  "model_run": {"model_name": "insights", "version": "0.1", "trained_at": "2026-12-12T02:00:00+07:00", "train_rows": 412},
  "data_days": 94,
  "items": [
    {
      "id": "3c5e7a9c-1d3f-4b5c-8e7a-9c1d3f5b7e14",
      "type": "forecast",
      "period": {"from": "2026-12-01", "to": "2026-12-31"},
      "reason_text": "Rp 240.000 over budget at this pace",
      "status": "new",
      "transaction": null,
      "payload": {
        "category_id": null,
        "forecast_idr": 6240000,
        "low_idr": 5900000,
        "high_idr": 6600000,
        "budget_idr": 6000000,
        "over_budget_idr": 240000,
        "series": [
          {"date": "2026-12-01", "actual_idr": 185000, "forecast_idr": null},
          {"date": "2026-12-31", "actual_idr": null, "forecast_idr": 6240000}
        ]
      },
      "created_at": "2026-12-12T02:00:00+07:00"
    },
    {
      "id": "4d6f8b0d-2e4a-4c6d-9f8b-0d2e4a6c8f25",
      "type": "anomaly",
      "period": null,
      "reason_text": "About 4x your usual GrabFood order of Rp 75.000",
      "status": "new",
      "transaction": {"id": "e5a7c9e1-3f5b-4d7e-8a9c-1e3f5b7d9a36", "amount_idr": 312000, "merchant": "GrabFood", "occurred_at": "2026-12-08T19:30:00+07:00"},
      "payload": {"usual_idr": 75000, "ratio": 4.2},
      "created_at": "2026-12-12T02:00:00+07:00"
    },
    {
      "id": "5e7a9c1e-3f5b-4d7e-a9c1-1e3f5b7d9a47",
      "type": "recurring",
      "period": null,
      "reason_text": "Netflix, every month around the 18th",
      "status": "new",
      "transaction": null,
      "payload": {"merchant": "Netflix", "next_date": "2026-12-18", "amount_idr": 186000, "account": {"id": "6f8b0d2f-4a6c-4e8f-b0d2-2f4a6c8e0b58", "name": "BCA card", "type": "card"}},
      "created_at": "2026-12-12T02:00:00+07:00"
    },
    {
      "id": "6f8b0d2f-4a6c-4e8f-b0d2-2f4a6c8e0b69",
      "type": "budget",
      "period": {"from": "2027-01-01", "to": "2027-01-31"},
      "reason_text": "Save Rp 1.500.000 by trimming Shopping and Food & drinks",
      "status": "new",
      "transaction": null,
      "payload": {
        "savings_target_idr": 1500000,
        "suggestions": [
          {"category_id": "8e3f5a7b-9c2d-4e4f-b6a8-0d1c3e5f7a92", "current_idr": 1000000, "suggested_idr": 700000},
          {"category_id": "7d2e4f6a-8b1c-4d3e-a5f7-9c0b2d4e6f81", "current_idr": 1800000, "suggested_idr": 1500000}
        ]
      },
      "created_at": "2026-12-12T02:00:00+07:00"
    }
  ]
}
```

- `model_run` is the latest run, or `null` before the first one (the screen then shows "Planned for after v1"). `data_days` is the number of days of transaction history the run used.
- `period` is the `daterange` column as `from` and `to`, both inclusive.
- `payload` by `type`:
  - `forecast`: `forecast_idr` with `low_idr` and `high_idr`, `budget_idr`, `over_budget_idr` (0 if under), and a daily `series`. `category_id` is `null` for the month total.
  - `anomaly`: the flagged `transaction`, `usual_idr` and `ratio`.
  - `recurring`: `merchant`, `next_date`, `amount_idr`, `account`.
  - `pattern`: `summary` text and `changes` (category, before and after amounts).
  - `budget`: `savings_target_idr` and per-category `current_idr` and `suggested_idr` (the "View" detail).
- Dismissed items are still returned (with their status); the PWA decides how to show them.

### `PATCH /insights/{id}`

Feedback (F27). Useful and Dismiss are toggles, so sending `"new"` clears the mark.

```json
{"status": "useful"}
```

Response `200`: the insight. 404, 422.

## 13. Screen coverage

Every element of the five Stitch screens, and where its data or action comes from. Login has no design screen; it is supabase-js (section 2).

### Home (`home.html`)

| Element | Source |
| --- | --- |
| "December 2026" | `GET /dashboard` `month` |
| Settings button | Leads to categories, rules, budgets and accounts (section 8, 9) |
| "Spent this month Rp 4.312.500" | `spent_idr` |
| "72% of Rp 6.000.000 budget" | `budget_used_pct`, `budget_total_idr` |
| "19 days left" | `days_left` |
| "3 waiting for review" | `review.total` |
| "2 drafted by the LLM, 1 possible duplicate" | `review.llm_drafts`, `review.possible_duplicates` |
| By category: "Food & drinks Rp 1.420.000 of 1.800.000" and bars | `by_category[].spent_idr`, `budget_idr`, `used_pct`, `near_limit` |
| Recent: "GrabFood, Food & drinks, Rp 68.000, GoPay, 12:41" | `recent[]` (merchant, category, amount, direction, account, `occurred_at`) |
| "See all" | Activity screen |

### Activity (`activity.html`)

| Element | Source |
| --- | --- |
| "Export CSV" | `GET /export/transactions.csv` with the current filters |
| Search "merchant or note" | `GET /transactions?q=` |
| "December" chip | `month` |
| "All accounts" chip | `account_id` (options from `GET /accounts`) |
| "Category" chip | `category_id` (options from `GET /categories`) |
| "Today, 12 December" and "Rp 110.300" | `day_totals[].date`, `spent_idr` |
| Row: "GrabFood, Food & drinks, Auto, Rp 68.000, GoPay" | `items[]` with `kind = "transaction"`: merchant, category, `source` label, amount, direction, account |
| Row: "BCA to GoPay, Not counted, Transfer, Rp 200.000, Own accounts" | `items[]` with `kind = "transfer"`: `from_account`, `to_account`, `amount_idr` |
| Tap a row to edit or delete | `GET`, `PATCH`, `DELETE /transactions/{id}`; mark or undo a transfer with `/transactions/transfer` |
| Loading more | `next_cursor` |

### Review (`review.html`)

| Element | Source |
| --- | --- |
| "3 to check" | `GET /review` `counts.total` |
| (no element) Retrying stale messages | `POST /sweep` in the background after the list loads; reload the list if `processed > 0` |
| "Drafted by the LLM", "From a BCA email at 10:22", "1 of 3" | `kind`, `account.name`, `source`, `received_at`, item position |
| "What the LLM saw, with 4 values masked" and the masked text | `llm.masked_count`, `llm.masked_text` |
| Amount, Merchant, Category, Account fields | `drafts[]` (options from `GET /categories`, `GET /accounts`) |
| Confirm | `POST /review/{id}/confirm` with the edited fields |
| Discard | `POST /review/{id}/discard` |
| "Possible duplicate, Tokopedia, Rp 245.000" | `kind = "possible_duplicate"`, `drafts[]` |
| "Same amount from a BCA email and an SMS, 40 s apart" | `account.name`, `source`, `duplicate_of.source`, `duplicate_of.seconds_apart` |
| Keep one, Keep both | `POST /review/{id}/keep-one`, `/keep-both` |
| "Drafted by the LLM from an OVO email at 08:10" | Same fields as the first card |

### Add (`add_transaction.html`)

| Element | Source |
| --- | --- |
| Expense, Income | `direction` `debit`, `credit` |
| Amount "Rp 28.000" | `amount_idr` |
| Merchant | `merchant`; as you type, `GET /categories/suggest` picks the category |
| Category chips | `GET /categories` |
| Account chips | `GET /accounts` |
| Date "Today, 12 Dec" | `occurred_at` (default now) |
| Note | `note` |
| "Next time, Kopi Kenangan is filed under Food & drinks automatically." | Shown when `GET /categories/suggest` finds no rule for that category; `save_rule: true` |
| "Save transaction" | `POST /transactions` |

### Insights (`insights.html`, P2)

| Element | Source |
| --- | --- |
| "Planned for after v1" | `model_run` is `null` |
| "Updated nightly from 94 days of data" | `data_days` |
| Month-end forecast "Rp 6.240.000", "5,9 to 6,6 jt", "Budget Rp 6 jt", "Rp 240.000 over budget", chart | `forecast` payload: `forecast_idr`, `low_idr`, `high_idr`, `budget_idr`, `over_budget_idr`, `series` |
| Unusual spending "Tue, 8 Dec, GrabFood, Rp 312.000", reason | `anomaly` item: `transaction`, `reason_text` |
| Useful, Dismiss | `PATCH /insights/{id}` |
| Recurring bills "Netflix, Due 18 December, Rp 186.000, BCA card" | `recurring` payload: `merchant`, `next_date`, `amount_idr`, `account` |
| "January budget plan, Save Rp 1.500.000 by trimming...", View | `budget` item: `reason_text`, `payload.suggestions` |

### Tab bar

Home, Activity, Add, Review, Insights: the five screens above. The Review tab badge is `review.total` from `GET /dashboard` (or `GET /review`).
