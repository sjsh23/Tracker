# Personal expense tracker PRD

Dec 11, 2026 · @josh\_work

> Exported from the Claude Doc on 13 December 2026 (after the budgets table change). Diagrams are rewritten as text below. Decisions made after this export are listed in `CLAUDE.md` under "Decisions since the PRD" and win over this file where they differ.

## Overview

A personal expense tracker for one iPhone user in Indonesia that records most transactions automatically, with no App Store release. Version 1 is a PWA backed by FastAPI and Supabase, fed by iOS Shortcuts that forward bank and e-wallet receipts by email or SMS.

**Problem.** Manual expense logging gets skipped, and iOS lets no app read bank push notifications. Most spending across BCA, e-wallets and ride or food apps therefore goes unrecorded.

**Product.** Transactions arrive from receipt emails and SMS, get parsed into amount, merchant, date and category, and appear in a mobile dashboard. Anything the parser can't read goes to a review queue instead of being dropped. A later release adds machine-learning insights on spending patterns.

**User.** One person (the owner), on iPhone, developing on a Windows laptop without a Mac. Currency is IDR.

## Goals, non-goals and success metrics

The main goal is that most spending gets recorded with no typing, and the rest takes under 15 seconds to add.

**Goals**

- Capture transactions automatically from every account that sends email or SMS receipts, each in under a minute.
- Never lose a transaction silently: unparsed messages go to a review queue.
- Parse messages that no regex parser matches with a free-tier LLM, which only ever sees a masked copy with no confidential data.
- Show monthly spending by category and by account, plus a budget for each category.
- Build a clean, labeled transaction history that machine-learning insights can learn from (next feature).
- Run at zero or near-zero monthly cost, with no App Store and no paid Apple account.

**Non-goals for v1**

- Reading iOS push notifications (not possible on iOS).
- Direct bank API or open banking integration.
- Multiple users, shared budgets or household accounts.
- Investments, net worth or loan tracking.
- A native iOS or Android app (Flutter is a later option, see Milestones).

**Success metrics** (measured after 4 weeks of daily use)

| Metric | Target |
| --- | --- |
| Share of transactions captured automatically | 70% or more |
| Regex parser accuracy on amount, merchant and date | 95% or more of auto-captured rows |
| LLM drafts accepted without edits in review | 80% or more |
| Confidential values found in the LLM request log | 0 |
| Time to add a manual transaction | Under 15 seconds |
| Time from receipt to row in the database | Under 1 minute |
| Days in the month with the app opened | 20 or more |
| Monthly running cost | Rp 0 to Rp 50.000 |

## Platform constraints

These limits set the architecture. Any feature that depends on removing one of them is out of scope.

| Constraint | Effect on the design |
| --- | --- |
| iOS gives no app access to other apps' notifications ([Apple Developer Forums](https://developer.apple.com/forums/thread/758584)) | Capture comes from email and SMS through Shortcuts automations, not from push notifications |
| Shortcuts can trigger on incoming email (sender, subject, account, recipient) and messages ([Apple Support](https://support.apple.com/guide/shortcuts/apdd711f9dff/ios)) | These two triggers are the automatic ingestion channels |
| Apple Pay isn't available in Indonesia | The Shortcuts Transaction trigger (Apple Wallet) can't be used |
| No App Store release, no paid Apple Developer account | Delivered as a PWA installed from Safari to the Home Screen |
| Development on Windows, no Mac | No Xcode, so native iOS builds would need a cloud Mac. A PWA avoids this |
| Free-tier hosting | Backend may sleep when idle, so ingestion must tolerate a slow first request |

## User stories

The first four stories make up the core loop: capture, parse, fix and see. Story 11 is the next feature.

1. When my bank or e-wallet emails a receipt, the transaction appears in the app in under a minute, without me opening anything.
2. When no regex parser matches a message, a free LLM reads a masked copy and drafts the transaction, so my name, account numbers and balance never leave the backend.
3. When a parse is uncertain or comes from the LLM, I see it in a review queue and can confirm or fix it in a few taps.
4. At any time I can see how much I've spent this month, by category and by account.
5. When I pay cash or a channel sends no receipt, I can add the transaction manually in under 15 seconds.
6. For push-only banks, I can screenshot the notification and send it to the app with one Back Tap.
7. I can set a monthly budget per category and see how much is left.
8. I can edit the category of a transaction, and the app learns the merchant for next time.
9. I can mark transfers between my own accounts so they don't count as spending.
10. I can export all transactions to CSV for my own analysis.
11. (Next feature) I open an Insights page that shows my forecast month-end spending, unusual transactions, recurring bills and how my habits are changing.

## Functional requirements

P0 items make up v1. P1 follows once the core loop has run for a few weeks. P2 is the next feature: machine-learning insights.

| ID | Area | Requirement | Priority |
| --- | --- | --- | --- |
| F1 | Ingestion | `POST /ingest` takes raw text, source (email, sms, screenshot, manual), sender and received time, and stores the raw message before parsing | P0 |
| F2 | Ingestion | Shortcuts automation per sender on the Email trigger, set to run immediately, sending the body to F1 | P0 |
| F3 | Ingestion | Shortcuts automation on the Message trigger for SMS senders | P0 |
| F4 | Ingestion | Duplicate check: the same sender, amount and time within 2 minutes is flagged, not inserted twice | P0 |
| F5 | Parsing | One regex parser per sender extracts amount, currency, merchant, date, direction (debit or credit) and account | P0 |
| F6 | Parsing | Messages no parser matches go to the LLM step (F7), then to the review queue | P0 |
| F7 | Parsing | Free-tier LLM turns masked text into JSON (amount placeholder, merchant, date, direction); results always go to review | P0 |
| F8 | Privacy | Masking before every LLM call: names, account and card numbers, phone numbers, emails, reference IDs, balances and amounts become placeholders; the mapping stays in the backend | P0 |
| F9 | Privacy | Fail-closed check: if a digit run of 4 or more, or a known personal value, survives masking, the LLM call is skipped and the message goes to review | P0 |
| F10 | Privacy | Every masked request and LLM response is logged for audit | P0 |
| F11 | Parsing | Back Tap screenshot flow: Extract Text from Image, then F1 with source = screenshot | P1 |
| F12 | Transactions | List, search, filter by date, account and category; edit and delete | P0 |
| F13 | Transactions | Manual add form with amount, merchant, category and account, defaulting to today | P0 |
| F14 | Transactions | Mark a pair of rows as an internal transfer, excluded from spending | P1 |
| F15 | Categories | Merchant keyword rules assign a category; editing a category can save a new rule | P0 |
| F16 | Categories | Text classifier on merchant names once 300 or more labeled rows exist | P1 |
| F17 | Budgets | Monthly budget per category with remaining amount and a warning at 80% | P1 |
| F18 | Dashboard | This month's total, spending by category, daily trend, and the last 10 transactions | P0 |
| F19 | Dashboard | Month-over-month comparison by category | P1 |
| F20 | Auth | Single-user login through Supabase Auth; every API call except F1 needs a session | P0 |
| F21 | Export | CSV export of transactions for a date range | P1 |
| F22 | Insights | Month-end spending forecast per category, shown with a range | P2 |
| F23 | Insights | Anomaly detection flags transactions unusual for their merchant, category, amount or time | P2 |
| F24 | Insights | Recurring payment detection (subscriptions, bills) with the next expected date and amount | P2 |
| F25 | Insights | Usage patterns: spending by weekday, time of day and category, with notes when a habit shifts | P2 |
| F26 | Insights | Budget suggestions per category from past spending and savings goals | P2 |
| F27 | Insights | Insights page in the PWA; each insight can be marked useful or dismissed, and that feedback is stored | P2 |
| F28 | ML ops | Nightly retraining job with versioned models and stored evaluation metrics | P2 |

## Non-functional requirements

The app holds a full record of personal spending, so security comes before features.

- **Security.** `/ingest` requires a long random token in a request header, stored only in the Shortcuts. Every other endpoint requires a Supabase session. HTTPS everywhere. Supabase row-level security is on for every table.
- **Secrets.** API keys and the ingest token live in environment variables, never in the repository. The ingest token can be rotated without code changes.
- **Privacy.** Raw messages are kept for re-parsing but trimmed to the transaction part where possible. The LLM only ever receives a masked copy of an unmatched message: no names, account or card numbers, phone numbers, balances or amounts. Masking fails closed, so a message that can't be fully masked is never sent.
- **Reliability.** The raw message is saved before parsing, so a parser bug never loses data. Re-parsing stored messages is a single command.
- **Latency.** Ingestion within 1 minute, allowing for a free-tier cold start. Dashboard loads in under 2 seconds on 4G.
- **Cost.** Free tiers wherever possible. The LLM step uses a free-tier API and stays within its rate limits. When a limit is hit, messages go straight to review.
- **Data portability.** Plain Postgres tables plus CSV export, so the data can leave the app.
- **Testability.** Each sender parser has unit tests built from real (anonymized) sample messages.

## Architecture and tech stack

Three parts: capture on the iPhone, one FastAPI service, and Supabase for storage and login.

```text
iPhone
  Mail and Messages        bank and e-wallet receipts arrive
  Shortcuts automations    Email and Message triggers, POST text to /ingest
  PWA in Safari            dashboard, review queue, manual add
FastAPI backend
  POST /ingest             checks token, saves raw message, then parses
  Parsers                  regex per sender, masked LLM fallback to review
  App API                  transactions, budgets, categories, CSV export
Supabase
  Postgres                 raw messages, transactions, rules, budgets
  Auth                     single-user login, row-level security
Free LLM API (Groq)        receives masked text only

Shortcuts -> /ingest -> Postgres;  Parsers -> LLM API (masked);  PWA <-> App API
```

Shortcuts send receipt text to `/ingest`, which saves it before parsing. The PWA talks only to the App API. The frontend is static and hosted separately from the backend. The ML insights (next feature) run as a nightly job in the same backend and write to their own tables.

| Layer | Choice | Reason |
| --- | --- | --- |
| Capture | iOS Shortcuts: Email and Message triggers, Back Tap for screenshots | The only automatic channels iOS allows |
| Frontend | PWA, framework still open (React + Vite, SvelteKit, or HTMX with FastAPI templates); Tailwind CSS | Installs from Safari with no Apple account |
| Charts | Recharts or Chart.js, depending on the framework | Category, trend and forecast charts |
| Backend | FastAPI + Pydantic (Python) | Parsing, masking and ML all in the owner's main language |
| Database and auth | Supabase: Postgres, Auth, row-level security | Plain SQL, free tier, login built in |
| LLM parser | [Groq](https://console.groq.com/docs/your-data) free tier, JSON output, Zero Data Retention turned on. [Gemini API](https://ai.google.dev/gemini-api/terms) free tier only as a backup | Groq says it doesn't train on inputs. Gemini's free-tier content may be read by human reviewers, and Google asks users not to send confidential data, so masking is required either way |
| Masking | Python regex rules plus a list of the owner's personal values (name, account numbers) | Runs before every LLM call, tested on real samples |
| ML insights (next feature) | scikit-learn (Isolation Forest, classifiers, clustering), statsmodels or Prophet for forecasts, PuLP or SciPy for budget optimization | Standard Python ML, runs on a free-tier server |
| Scheduling | GitHub Actions cron or APScheduler for the nightly ML job | No extra paid service |
| Hosting | Vercel or Cloudflare Pages for the frontend; Render, Railway or Fly.io for the backend | Free tiers, deploy on push to GitHub |
| Tooling | GitHub, VS Code, uv for Python environments | Standard, works on Windows |

## Data model

Ten Postgres tables in Supabase, three of them for the LLM and ML features. Budgets have their own table, one row per category per month, so past budgets are kept for the budget optimizer. Amounts are stored as whole rupiah in `bigint` to avoid floating-point errors.

| Table | Key columns | Purpose |
| --- | --- | --- |
| `raw_messages` | id, source, sender, subject, body, received\_at, parser\_id, parse\_status (pending, parsed, llm, review, failed, duplicate) | Every incoming message, saved before parsing |
| `transactions` | id, raw\_message\_id (nullable), account\_id, category\_id, amount\_idr, direction (debit, credit), merchant, occurred\_at, status (confirmed, review), source (regex, llm, manual), is\_transfer, note | One row per spending or income event |
| `accounts` | id, name (BCA, GoPay, OVO, Cash), type (bank, ewallet, cash, card), sender\_match | Where money moved from or to |
| `categories` | id, name, parent\_id | Category tree |
| `budgets` | id, category\_id, month (first day of the month), amount\_idr | One budget per category per month, with history kept |
| `merchant_rules` | id, pattern, category\_id, created\_from (manual, edit) | Keyword rules for auto-categorizing |
| `parsers` | id, sender\_match, name, version, active | Which parser handles which sender, for debugging and re-parsing |
| `llm_requests` | id, raw\_message\_id, provider, model, masked\_text, response\_json, mask\_check (passed, blocked), created\_at | Audit log showing exactly what the LLM saw. The placeholder map is never stored |
| `insights` | id, type (forecast, anomaly, recurring, pattern, budget), period, payload\_json, reason\_text, model\_run\_id, transaction\_id (nullable, for alerts about one transaction), status (new, useful, dismissed), created\_at | What the Insights page shows, plus feedback |
| `model_runs` | id, model\_name, version, trained\_at, train\_rows, metrics\_json | Model versions and evaluation results |

`raw_messages` to `transactions` is one-to-many: a message can hold several transactions, and manual rows have no message.

**Entity relationship diagram**

The full ERD, as text, is in `docs/data-model.md`.

Bold rows are keys; 1 and N mark each end of a relationship, and the loop on `categories` is its parent category. Every table also has a `user_id` column pointing to Supabase's `auth.users`, so row-level security can limit each row to its owner; it is left off the diagram to keep it readable.

## Ingestion flow and parsing design

Every message is saved first and then takes one of three paths: duplicate, auto-confirmed, or review.

1. A Shortcut sends the message text to `/ingest`.
2. The backend checks the token and saves the raw message.
3. Duplicate? Yes: mark it duplicate and stop. No: continue.
4. Does a regex parser match the sender? Yes: categorize by merchant rules and save the transaction as confirmed. No: mask the text, send it to the free LLM, and put the draft in the review queue.
5. In the review queue you confirm or fix the draft, and it becomes a saved transaction.

Only regex-parsed rows are confirmed automatically. LLM output always waits for a human check.

**Parser design**

- One parser module per sender (for example `bca_email.py`, `gopay_email.py`), chosen by sender address or SMS sender ID.
- Each parser returns a list of transactions with amount, merchant, date, direction and account. An empty list means no match.
- Amounts are normalized from Indonesian formats (`Rp 1.250.000,00`) to whole rupiah.
- Each parser has unit tests from at least 5 real, anonymized samples per sender, including edge cases (refunds, top-ups, transfers).
- Parser version is stored on each message, so a fixed parser can re-run on old failures.

**Shortcut design**

- One automation per sender, filtered by sender address or subject, set to run immediately.
- Actions: get the message body, then `Get Contents of URL` with POST, a JSON body and the `X-Ingest-Token` header.
- On failure, retry once, then save the text to a note for manual entry.

**Masking design**

The LLM gets placeholders instead of real values and only picks which placeholder means what. Real values are swapped back in the backend.

1. Replace sensitive values with typed placeholders: `[AMOUNT_1]`, `[BALANCE_1]`, `[ACCOUNT_1]`, `[CARD_1]`, `[NAME_1]`, `[PHONE_1]`, `[EMAIL_1]`, `[REF_1]`.
2. Rules: a number after "Saldo" or "Balance" becomes a balance; any other number with `Rp`, `IDR` or thousand separators becomes an amount; any other run of 4 or more digits becomes an account, card or reference; the owner's name and account numbers come from a private config list.
3. Merchant names (for example `GRAB*FOOD`) stay readable, because the LLM needs them and they aren't personal.
4. The placeholder map lives in memory for that request only.
5. The LLM returns JSON that names placeholders, for example `"amount": "[AMOUNT_1]"`. The backend swaps in the real values, checks them, and sends the row to review.
6. Before sending, the fail-closed check (F9) runs; afterwards the masked text is logged (F10).

```text
Before: Transfer Rp 250.000 ke SITI AMINAH rek 1234567890 berhasil. Saldo Rp 4.120.500
After:  Transfer [AMOUNT_1] ke [NAME_1] rek [ACCOUNT_1] berhasil. Saldo [BALANCE_1]
```

Regex masking can miss an unusual format. The fail-closed check, the audit log and unit tests on real samples are the safety net.

## Next feature: ML usage insights

After about 3 months of clean data, a nightly job trains small models on the transaction history and shows the results on an Insights page. Every insight states its reason in plain words, for example "3x your usual weekly Grab spend".

| Insight | Method | Data needed | Discipline |
| --- | --- | --- | --- |
| Month-end forecast | Time-series model per category (exponential smoothing or Prophet), shown with a range | 3 months | AI, forecasting |
| Unusual transactions | Isolation Forest on amount, merchant, category, hour and weekday | 2 months | AI, anomaly detection |
| Recurring payments | Interval and amount similarity per merchant | 3 occurrences per merchant | Software engineering, rules plus ML |
| Usage patterns | Clustering weeks by category mix (k-means), plus change detection | 3 months | Data mining |
| Budget suggestions | Linear program that splits income across categories to hit a savings target, bounded by past spending | 3 months and a savings target | Management science |
| Category classifier (F16) | TF-IDF plus logistic regression on merchant text | 300 labeled rows | AI, classification |

- **Software engineering:** a versioned training pipeline, unit tests for features and models, CI, and model metadata in `model_runs`.
- **AI:** forecasting, anomaly detection and classification, each judged by a metric: MAE for forecasts, precision for anomalies, F1 for the classifier.
- **Management science:** budget optimization as a linear program, plus forecast-driven what-if scenarios ("if dining stays at this rate, savings fall short by X").
- **Feedback loop:** "useful" and "dismissed" marks become labels for measuring and tuning the models. Target: 50% or more of insights marked useful.

## Milestones and roadmap

The receipt audit comes first because it decides whether automatic capture can reach the 70% target.

| Phase | Contents | Gate to pass before the next phase |
| --- | --- | --- |
| 0. Audit | List accounts, make a test purchase on each, check which send email or SMS | Gate 1: most spending by value arrives as email or SMS |
| 1. Ingestion spike | Supabase tables, `/ingest` with one parser, one Shortcut for one sender | Gate 2: a real receipt lands in the database in under a minute |
| 2. Core v1 (P0) | Parsers for all senders, masked free LLM, PWA list, add, edit, dashboard, login | Gate 3: 4 weeks of daily use |
| 3. Improve (P1) | Back Tap OCR, budgets, transfers, classifier, CSV export | Gate 4: about 3 months of clean data |
| 4. Insights (P2) | Forecasts, anomaly alerts, recurring bills, budget optimizer | |

If Gate 1 fails, the plan shifts to the Back Tap screenshot flow and fast manual entry before anything else. Phase 4 waits for about 3 months of clean data, because the models need history to learn from. A later, optional phase 5 is a Flutter app, mainly for Android notification capture.

## Risks and mitigations

The biggest risk is coverage: if key accounts only send push notifications, automatic capture falls well short of 70%.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Main bank or e-wallet sends no email or SMS for everyday transactions | High | High | Audit every account before building (Milestone 0). Fall back to the Back Tap screenshot flow and manual add |
| Masking misses a confidential value and it reaches the LLM | Medium | High | Fail-closed check (F9), audit log (F10), masking unit tests on real samples, Groq with Zero Data Retention turned on |
| Free LLM tier changes its limits or terms, or is removed | Medium | Medium | Provider sits behind one interface so it can be swapped; on failure, messages go to review; recheck terms every few months |
| Sender changes its email format and the parser breaks | Medium | Medium | Raw messages are always saved; the LLM step and review queue catch failures; re-parse after a fix |
| Shortcuts automation stops running or asks for confirmation after an iOS update | Medium | High | Daily check: alert when no message has arrived in 48 hours; keep the setup steps documented |
| LLM returns a wrong amount or merchant | Medium | Medium | LLM rows always go to review; the amount must match a placeholder from the map |
| Too little data for the ML models, or noisy alerts | High at first | Medium | Gate 4 waits for 3 months of data; start with simple baselines; tune on "useful" and "dismissed" feedback |
| Ingest endpoint leaked, so someone writes fake rows | Low | Medium | Secret header token, rate limit, rotate the token on any doubt |
| Free-tier backend sleeps and the Shortcut times out | Medium | Low | Shortcut retries once; raw text kept on the phone if both attempts fail |
| Same transaction captured twice (email and SMS) | Medium | Medium | Duplicate check in F4; review queue for near matches |

## Open questions

- [ ] Which accounts send an email or SMS for every transaction (BCA, e-wallets, credit card, Gojek, Grab, Shopee)?
- [ ] Which mail app and account receive bank emails, and does the Shortcuts Email trigger fire for that account?
- [ ] Frontend framework: React, SvelteKit or HTMX with FastAPI templates?
- [ ] Backend host: Render, Railway or Fly.io, based on current free-tier limits?
- [ ] Groq or Gemini free tier for the LLM parser, and can Zero Data Retention be turned on for the free Groq plan?
- [ ] Is income tracking (salary, transfers in) needed in v1, or spending only?
- [ ] Which insight to build first: month-end forecast, unusual transactions or recurring bills?
- [ ] What savings target should the budget optimizer aim for?
- [ ] Is Android notification capture through Flutter worth a later phase?
