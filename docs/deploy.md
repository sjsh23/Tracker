# Deploy

Account and hosting setup, done once by you (Josh). Work top to bottom: each part uses values from the one before. Keep the values in your password manager as you go; they all end up in `.env` or Vercel, never in git.

Both the backend and the frontend run on **Vercel Hobby**: free, no card, meant for personal non-commercial use, which fits this app. They are two Vercel projects from the same repo.

| Part | You end up with |
| --- | --- |
| 1. Supabase | Database with the schema and seed, your user, keys |
| 2. Local `.env` | The backend runs against Supabase on your laptop |
| 3. GitHub | Code at `github.com/sjsh23/Tracker`, CI running |
| 4. Vercel backend | Backend at `https://<backend>.vercel.app` |
| 5. Vercel frontend | Frontend at `https://<frontend>.vercel.app` |
| 6. Connect them | The hosted Home shows "Server online" |
| 7. Ingest check (step 4) | A test message becomes an LLM draft on the hosted backend |
| 8. App API check (step 5a) | Your login works against the hosted API; sign-ups are off |
| 9. App screens check (step 5b) | Test data, then Home and Activity checked on the phone |
| 10. Install and review check (step 5c) | The app installed on the iPhone; a manual expense and a confirmed LLM draft |

## 1. Supabase

1. **Create the project.** supabase.com > New project.
   - Region: the project is in **Northeast Asia (Seoul)** (`ap-northeast-2`). The backend's Vercel region `icn1` is also Seoul, so database calls stay in one city. If you ever recreate the project in another region, change `regions` in `backend/vercel.json` to match.
   - Database password: letters and digits only (other characters would need URL-encoding in `DATABASE_URL`). Save it.
2. **Copy three values.**
   - `SUPABASE_URL`: Project Settings > Data API > Project URL (`https://<ref>.supabase.co`).
   - `SUPABASE_PUBLISHABLE_KEY`: Project Settings > API Keys > the publishable key (`sb_publishable_...`). If the page only shows legacy keys, click "Create new API keys" first.
   - `DATABASE_URL`: the **Connect** button at the top of the dashboard > **Transaction pooler** > the URI (host `...pooler.supabase.com`, port **6543**). Put your database password in place of `[YOUR-PASSWORD]`.
     - Why the transaction pooler: Vercel runs the backend in many short-lived instances that freeze between requests. In transaction mode an idle connection from a frozen instance holds no Postgres connection; in session mode it would, and the session pool is small. `backend/app/db.py` explains the details.
     - Not "Direct connection": that one is IPv6 only.
3. **Create your user.** Authentication > Users > Add user > Create new user, with your email and a password, "Auto confirm" on. Copy its **User UID**: that is `OWNER_USER_ID`.
4. **Create a test user** the same way (for example `test2@example.com`). It only exists to prove you can't see each other's rows; you can delete it after step 7.
5. **Run the SQL**, in SQL Editor > New query, one file at a time:
   1. `supabase/migrations/0001_initial_schema.sql`
   2. `supabase/migrations/0002_transfers_retries_discard.sql`
   3. `supabase/seed.sql`, after replacing the all-zeros `owner_id` with your User UID. Paste the edited text into the editor, but don't save that change in the repo.
6. **Pick the login-check mode.** Open `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json` in a browser.
   - It lists a key: the project uses signing keys. Keep `SUPABASE_JWT_VERIFY=jwks`.
   - It shows `"keys": []`: the project is on the legacy shared secret. Either switch it in Project Settings > JWT Keys (Supabase recommends this; then the URL lists a key), or set `SUPABASE_JWT_VERIFY=auth_server`.
7. **Prove row-level security.** Open `supabase/checks/supabase_rls_check.sql`, paste the **test** user's id on the `second_user` line, and run it in the SQL editor. "Success. No rows returned" means it passed. An error starting with `FAIL` says what is wrong.

## 2. Local `.env`

1. Copy `.env.example` to `.env` in the repo root (git ignores `.env`).
2. Fill in `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWT_VERIFY`, `DATABASE_URL` and `OWNER_USER_ID` from part 1, plus `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` (the same two values).
   - Already have a `.env` from before the move to Vercel? Replace `DATABASE_URL` with the **transaction pooler** URI (port 6543).
3. Generate `INGEST_TOKEN`, then `CRON_SECRET` the same way (two different values):
   ```
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
4. Leave the LLM and masking values as they are for now (step 4 fills them in), and keep `LLM_ENABLED=false` until then.
5. Check the database from `backend/`:
   ```
   uv run python -m scripts.check_db
   ```
   It should end with `OK` (10 tables with row-level security, 2 claim functions, your user, 7 categories, 4 accounts, 5 budgets this month).

## 3. GitHub

The repo `sjsh23/Tracker` exists. Check that it is **Private** (Settings > General > Danger Zone shows "Change visibility"). Claude pushes `main`; the first push opens a GitHub sign-in window from Git Credential Manager. Afterwards the **Actions** tab should show a green "CI" run (backend lint and tests, frontend build).

## 4. Vercel backend

1. vercel.com > Sign up > **Continue with GitHub**, on the **Hobby** plan (no card). When Vercel asks to install its GitHub app, give it access to `sjsh23/Tracker` only.
2. **Add New > Project** > import `sjsh23/Tracker`.
   - Project name: for example `tracker-backend` (it becomes `https://tracker-backend.vercel.app`, or close to it if the name is taken).
   - **Root Directory**: click Edit and pick `backend`.
   - **Framework Preset**: FastAPI (it should be detected). Leave the build settings as they are.
   - Vercel reads the rest from the repo: the app is `app.main:app` (`[tool.vercel]` in `backend/pyproject.toml`), Python 3.12 and the packages come from `pyproject.toml` and `uv.lock`, and `backend/vercel.json` sets the region (`icn1`, Seoul) and a 60 s time limit per request.
3. **Environment Variables**, before the first deploy (environment: Production):

   | Key | Value |
   | --- | --- |
   | `DATABASE_URL` | From part 1 (transaction pooler, port 6543) |
   | `SUPABASE_URL` | From part 1 |
   | `SUPABASE_PUBLISHABLE_KEY` | From part 1 |
   | `SUPABASE_JWT_VERIFY` | `jwks` (or `auth_server`, from part 1 step 6) |
   | `OWNER_USER_ID` | Your User UID |
   | `INGEST_TOKEN` | The same value as in `.env` |
   | `CRON_SECRET` | The same value as in `.env` |
   | `LLM_ENABLED` | `false` |
   | `FRONTEND_ORIGINS` | `http://localhost:5173` for now (part 6 adds the real one) |

   Don't set `TZ`: functions run in UTC, and the code always converts to Asia/Jakarta itself.
4. **Deploy.** The first build takes a minute or two. Then open, on the project's production domain (here `https://tracker-neon-beta.vercel.app`, listed under Settings > Domains):
   - `/health`: should show `{"status":"ok"}`;
   - `/health/db`: should show `{"status":"ok"}`. `{"status":"error"}` means the database connection failed; the function log (project > Logs) shows the error type. Usually it is a typo in `DATABASE_URL` or the session pooler URI (port 5432) instead of the transaction pooler.
5. **Check the region**: Settings > Functions > Function Region should say Seoul (`icn1`). Hobby allows exactly one region.

Good to know:

- **Gotcha: always use the production domain** (`https://tracker-neon-beta.vercel.app`), never the long `https://<project>-<team>.vercel.app` URL. The long one is behind Vercel's login (Deployment Protection): it answers 302 to `vercel.com/sso-api`, which the browser reports as a CORS error, not as a redirect. This applies everywhere the backend URL goes: `VITE_API_BASE_URL` (part 5) and the iOS Shortcuts.
- A cold start (first request after idle time) takes a few seconds, not a minute.
- Nothing runs after a response is sent, and Hobby cron runs at most once a day; that is why the retry sweeper works the way `docs/api.md` section 4 describes.
- Changing an environment variable applies only to the **next** deployment: after an edit, Deployments > latest > Redeploy.
- Every push to `main` deploys both projects.

## 5. Vercel frontend

1. **Add New > Project** > import `sjsh23/Tracker` again.
   - Project name: for example `tracker`.
   - **Root Directory**: `frontend`.
   - **Framework Preset**: Vite (detected). Build command `npm run build` and output `dist` are the defaults.
   - `frontend/vercel.json` sends every unknown path to `index.html`, so links such as `/review` load the app. Real files (scripts, the service worker, the manifest) are served as they are.
2. **Environment Variables** (Production):

   | Name | Value |
   | --- | --- |
   | `VITE_API_BASE_URL` | The backend's production URL from part 4, no trailing slash |
   | `VITE_SUPABASE_URL` | From part 1 |
   | `VITE_SUPABASE_PUBLISHABLE_KEY` | From part 1 |

   **Gotcha:** give the `VITE_*` variables the type **Config**, not **Secret**. Vercel refuses to save a Secret whose name has a public framework prefix such as `VITE_`, because those values end up in the browser bundle anyway. (None of them is secret: the publishable key is meant for the browser.)
3. Settings > Build and Deployment > Node.js Version: `22.x` (the same as CI).
4. Deploy. You get `https://<frontend>.vercel.app`.

## 6. Connect them

1. Backend project > Settings > Environment Variables: set `FRONTEND_ORIGINS` to `https://<frontend>.vercel.app,http://localhost:5173` (no trailing slash). Then Deployments > latest > **Redeploy**, so the change takes effect.
2. Open `https://<frontend>.vercel.app` on your phone or laptop. The placeholder Home shows the month, "Spent this month Rp 0" and **Server online**. "Waking the server" for a few seconds is normal after idle time. "Server unreachable" usually means a typo in `VITE_API_BASE_URL` or `FRONTEND_ORIGINS`.
3. Open `https://<frontend>.vercel.app/review`: it should show the same placeholder, not a 404 (that proves the rewrite).

Send Claude the two Vercel URLs, the `/health/db` result and the `check_db` output; step 3 of `docs/tasks.md` is then checked and ticked.

## 7. Ingest check (step 4)

Proves the hosted `/ingest` path end to end with a fake message, and that the daily cron endpoint is protected. Run the commands in Git Bash.

1. **Cloudflare Workers AI** (free plan, no card).
   1. dash.cloudflare.com > sign up or log in > **AI** > **Workers AI** > **Use REST API**.
   2. Copy the **Account ID**.
   3. **Create a Workers AI API Token** > Create API Token > copy it (it is shown once). It has the Workers AI Read and Edit permissions.
   4. Read Cloudflare's Workers AI privacy terms once: only masked text is ever sent, but it is worth knowing what they keep.

   The free plan gives 10,000 neurons a day, reset at 00:00 UTC (07:00 in Jakarta). One message costs about 37 neurons with the model below, so about 250 a day.
2. **Check it from your laptop.** In your local `.env`:
   ```
   LLM_BASE_URL=https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
   LLM_API_KEY=<the token>
   LLM_MODEL=@cf/meta/llama-3.3-70b-instruct-fp8-fast
   LLM_JSON_MODE=off
   LLM_ENABLED=true
   ```
   Then from `backend/`:
   ```
   uv run python -m scripts.check_llm
   ```
   It sends one fake, already masked message and should end with `OK` (one debit of 189000) in a few seconds. `LLM_JSON_MODE=off` is the default, so you can leave it out. With `json_object`, Cloudflare's JSON mode garbled this model's answer (`bad_schema`, `transactions` came back as `":[{"`) and every message stayed `pending`; the backend now refuses to start with that combination. `off` answered correctly in about 1 s.
3. **Backend environment variables** (Vercel backend project > Settings > Environment Variables, Production, type Secret):

   | Key | Value |
   | --- | --- |
   | `LLM_BASE_URL` | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1` |
   | `LLM_API_KEY` | The token from step 1 |
   | `LLM_MODEL` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` |
   | `LLM_JSON_MODE` | `off`, or leave it out (`off` is the default) |
   | `LLM_ENABLED` | `true` |
   | `MASK_NAMES` | Your name as receipts write it, comma separated (for example `YOUR NAME,Y NAME`) |
   | `MASK_NUMBERS` | Your account and card numbers, digits only, comma separated |

   `CRON_SECRET` is already set from part 4. Then Deployments > latest > **Redeploy**. With `LLM_ENABLED=true` and any `LLM_*` value missing, the backend refuses to start: `/health` then fails, which is the signal.
4. **Cron job.** Settings > Cron Jobs should list `/cron/sweep`, daily at 20:00 UTC (03:00 in Jakarta).
5. **Test account.** A draft needs an account that matches the sender. In the Supabase SQL editor (your User UID in place of the zeros):
   ```sql
   insert into public.accounts (user_id, name, type, sender_match)
   values ('00000000-0000-0000-0000-000000000000', 'Test', 'bank', 'test.example.com');
   ```
6. **Send a fake message**, with your `INGEST_TOKEN`:
   ```bash
   API=https://tracker-neon-beta.vercel.app
   curl -s -X POST "$API/ingest" \
     -H "X-Ingest-Token: <INGEST_TOKEN>" -H "Content-Type: application/json" \
     -d '{"source":"email","sender":"bank@test.example.com","subject":"Notifikasi Transaksi","body":"Pembayaran Rp 189.000 ke TOKO CONTOH berhasil dari rek 9876543210. Saldo Rp 4.120.500. Ref 88812345"}'
   ```
   Expect `"status":"llm"` and one transaction of `189000`, `debit`, merchant `TOKO CONTOH`, status `review`. `"status":"pending"` means the LLM call failed (token, model, the daily free limit, or Cloudflare itself; `check_llm` shows which); `"failed"` means the account or `LLM_ENABLED` is not set up.
7. **Check what the LLM saw**, in the SQL editor:
   ```sql
   select masked_text, mask_check, response_json
   from public.llm_requests order by created_at desc limit 1;
   ```
   `masked_text` must show only placeholders (`[AMOUNT_1]`, `[ACCOUNT_1]`, `[BALANCE_1]`, `[REF_1]`), none of the numbers.
8. **Cron endpoint**:
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" "$API/cron/sweep"                                       # 401
   curl -s -H "Authorization: Bearer <CRON_SECRET>" "$API/cron/sweep"                               # {"processed":0}
   ```
9. **Clean up** the test rows:
   ```sql
   delete from public.transactions
   where account_id = (select id from public.accounts where name = 'Test');
   delete from public.raw_messages where sender = 'bank@test.example.com';  -- also removes its llm_requests rows
   delete from public.accounts where name = 'Test';
   ```

Send Claude the `/ingest` response (amounts are fake, so it is safe to paste) and the two cron results; step 4 of `docs/tasks.md` is then ticked.

## 8. App API check (step 5a)

Proves that the hosted app endpoints accept your Supabase login and refuse everyone else. Needs the step 5a commit deployed on Vercel. Run the commands in Git Bash.

1. **Turn off sign-ups.** Supabase dashboard > **Authentication** > **Sign In / Providers** (on some dashboards: Authentication > Settings) > turn off **Allow new users to sign up** > Save. The publishable key and project URL are in the frontend bundle, so anyone could otherwise create an account. The backend would answer 403 to such an account (it is not `OWNER_USER_ID`), but there is no reason to let it exist. Your own user and the test user from part 1 keep working.
2. **Get a session token** for your own user. `read -s` keeps the password off the screen and out of bash history, and `printf` (a shell builtin) passes it to `curl` on standard input, so it never shows in the process list either:
   ```bash
   API=https://tracker-neon-beta.vercel.app
   SUPABASE_URL=https://<ref>.supabase.co
   KEY=<SUPABASE_PUBLISHABLE_KEY>
   read -r -p "Email: " EMAIL
   read -r -s -p "Password: " PASSWORD; echo
   TOKEN=$(printf '{"email":"%s","password":"%s"}' "$EMAIL" "$PASSWORD" \
     | curl -s -X POST "$SUPABASE_URL/auth/v1/token?grant_type=password" \
         -H "apikey: $KEY" -H "Content-Type: application/json" -d @- \
     | python -c "import json,sys; print(json.load(sys.stdin).get('access_token', ''))")
   unset PASSWORD
   [ -n "$TOKEN" ] && echo "got a token" || echo "login failed"
   ```
   (A password containing `"` or `\` needs escaping in the JSON; change it or escape it.)
3. **Call the API with and without it**:
   ```bash
   for path in /dashboard /review /transactions /accounts; do
     printf "%-14s with token: %s  without: %s\n" "$path" \
       "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" "$API$path")" \
       "$(curl -s -o /dev/null -w '%{http_code}' "$API$path")"
   done
   curl -s -H "Authorization: Bearer $TOKEN" "$API/dashboard" | head -c 400; echo
   unset TOKEN
   ```
   Expect `200` with the token and `401` without it on every line. The dashboard shows this month's totals and the budgets (carried forward from last month if this month had none). A `403` with your token means `OWNER_USER_ID` on Vercel is not your User UID.

Send Claude the table of status codes; step 5a of `docs/tasks.md` is then ticked.

## 9. App screens check (step 5b)

The database has no transactions yet, so this part adds test data first. Every test row has the note `TEST-5b`, so one statement removes them all afterwards.

1. **Add the test data.** Paste this into the Supabase SQL editor and run it (it should say 26 rows). It finds your user from your BCA account and the seed's accounts and categories by name, so nothing needs filling in:
   - 21 rows this month and 5 last month, so Activity has a second page (20 per page) and the month chip has something to show;
   - all four accounts, six categories, the three source badges (Auto, LLM, Manual) and three credits (salary, cashback, refund);
   - Shopping at 870.000 of its 1.000.000 budget (87%), so its bar shows the near-limit colour.
   ```sql
   -- 26 test transactions, every one with note 'TEST-5b'.
   -- This month's dates wrap to today (Jakarta) and are capped at now: none is in the future.
   with
     base as (
       select date_trunc('month', now() at time zone 'Asia/Jakarta') as this_month,
              extract(day from now() at time zone 'Asia/Jakarta')::int as today
     ),
     rows (months_ago, day, at_time, account, category, direction, amount, merchant, source) as (
       values
         (0,  0, '08:05', 'Cash',  'Food & drinks', 'debit',    28000, 'Kopi Kenangan',     'manual'),
         (0,  0, '12:41', 'GoPay', 'Food & drinks', 'debit',    68000, 'GrabFood',          'regex'),
         (0,  1, '19:03', 'BCA',   'Shopping',      'debit',   245000, 'Tokopedia',         'regex'),
         (0,  1, '09:10', 'BCA',   'Groceries',     'debit',    42300, 'Indomaret',         'llm'),
         (0,  2, '07:45', 'GoPay', 'Transport',     'debit',    23500, 'Gojek GoRide',      'regex'),
         (0,  2, '18:20', 'BCA',   'Bills',         'debit',   412000, 'PLN token listrik', 'regex'),
         (0,  3, '13:15', 'OVO',   'Food & drinks', 'debit',    55000, 'Solaria',           'regex'),
         (0,  3, '10:00', 'BCA',   'Others',        'credit', 8500000, 'Salary',            'manual'),
         (0,  4, '20:30', 'BCA',   'Shopping',      'debit',   310000, 'Shopee',            'llm'),
         (0,  5, '08:30', 'GoPay', 'Transport',     'debit',    18000, 'Grab Bike',         'regex'),
         (0,  5, '12:10', 'Cash',  'Food & drinks', 'debit',    35000, 'Warung Padang',     'manual'),
         (0,  6, '16:45', 'BCA',   'Groceries',     'debit',   187500, 'Superindo',         'regex'),
         (0,  7, '11:00', 'OVO',   'Others',        'credit',   15000, 'OVO cashback',      'regex'),
         (0,  8, '21:05', 'BCA',   'Shopping',      'debit',   315000, 'Uniqlo',            'manual'),
         (0,  9, '09:30', 'BCA',   'Bills',         'debit',   350000, 'Telkomsel',         'regex'),
         (0, 10, '12:55', 'GoPay', 'Food & drinks', 'debit',    72000, 'ShopeeFood',        'llm'),
         (0, 11, '17:40', 'BCA',   'Shopping',      'credit',  120000, 'Tokopedia refund',  'regex'),
         (0, 12, '08:15', 'GoPay', 'Transport',     'debit',    25500, 'Gojek GoRide',      'regex'),
         (0, 13, '19:30', 'Cash',  'Food & drinks', 'debit',    48000, 'Bakso Pak Kumis',   'manual'),
         (0, 14, '10:20', 'BCA',   'Others',        'debit',    99000, 'Netflix',           'regex'),
         (0, 15, '14:05', 'OVO',   'Groceries',     'debit',    64000, 'Alfamart',          'llm'),
         (1,  2, '12:00', 'GoPay', 'Food & drinks', 'debit',    54000, 'GrabFood',          'regex'),
         (1,  8, '18:30', 'BCA',   'Shopping',      'debit',   199000, 'Tokopedia',         'regex'),
         (1, 14, '09:00', 'BCA',   'Bills',         'debit',   405000, 'PLN token listrik', 'regex'),
         (1, 20, '08:10', 'Cash',  'Food & drinks', 'debit',    26000, 'Kopi Kenangan',     'manual'),
         (1, 26, '07:50', 'GoPay', 'Transport',     'debit',    21000, 'Gojek GoRide',      'regex')
     )
   insert into public.transactions
     (user_id, account_id, category_id, amount_idr, direction, merchant, occurred_at, status, source, note)
   select a.user_id, a.id, c.id, r.amount, r.direction, r.merchant,
          least(
            (case when r.months_ago = 0
                  then b.this_month + make_interval(days => r.day % b.today)
                  else b.this_month - interval '1 month' + make_interval(days => r.day)
             end + r.at_time::time) at time zone 'Asia/Jakarta',
            now() - interval '1 minute'  -- a row on today's date never lands later than now
          ),
          'confirmed', r.source, 'TEST-5b'
   from rows r
   cross join base b
   join public.accounts a
     on a.name = r.account
    and a.user_id = (select user_id from public.accounts where name = 'BCA')
   join public.categories c
     on c.name = r.category and c.user_id = a.user_id;
   ```
2. **Check on the phone and the laptop**: open `https://tracker-lun6.vercel.app` and log in (iOS offers the saved password).
   - **Home**: this month's total, the budget bar and days left, By category with Shopping in apricot, and Recent with the 3 newest rows.
   - **Activity**: rows grouped by day with day totals. Scroll to the end: the 21st row loads as a second page. Try the search (for example `kopi`, `bca`, `llm`), the month chip (last month shows 5 rows), the account chip and the category chip.
   - **Edit**: tap a row, change its category (keep the "Next time..." box ticked), save; then open another row, tap Delete, and tap again to confirm. Change merchants or categories when testing, not the note, or the cleanup misses that row.
   - **Tabs**: move between all five tabs; Add and Review show a short "comes next" note, and Insights says "Planned for after v1". The Review badge appears only when something waits for review (none in this test data).
3. **Clean up** when done:
   ```sql
   delete from public.transactions where note = 'TEST-5b';
   ```
   A merchant rule saved during the edit test stays. To remove rules saved from an edit today:
   ```sql
   delete from public.merchant_rules where created_from = 'edit' and created_at > now() - interval '1 day';
   ```

Tell Claude what worked and what looked wrong; step 5b of `docs/tasks.md` is then ticked.

## 10. Install and review check (step 5c)

Proves the installed app end to end: install it on the iPhone, add an expense by hand, and confirm an LLM draft made from a fake message. Needs the step 5c commit deployed on Vercel. Every test row is marked (`TEST-5c` in the note, or the sender `bank@test.example.com`), so the cleanup at the end finds them all.

1. **Install the app** on the iPhone: open `https://tracker-lun6.vercel.app` in **Safari** (not another browser), tap **Share** > **Add to Home Screen** > **Add**. The icon shows "Rp" on dark.
2. **Log in inside the installed app.** It has its own storage, separate from Safari, so it starts logged out; iOS offers the saved password. After a later deploy, the app picks up the new version on the next launch (sometimes the second): close it from the app switcher and open it again.
3. **Tabs**: move between all five; Insights says "Planned for after v1".
4. **Add**: tap Add, enter an amount, type a merchant, pick a category and an account, and put `TEST-5c` in **Note**. Then:
   - a merchant with a saved rule (for example one you saved in the 5b edit test) picks its category as you type;
   - picking a category for a merchant of 4 or more letters with no rule shows "Next time, ... is filed under ... automatically." (leave it ticked); a merchant shorter than 4 letters never shows it;
   - Save transaction goes to Activity with "Saved" or "Saved, and the rule too".
5. **Recreate the Test account.** Part 7's cleanup deleted it. In the Supabase SQL editor (it finds your user from your BCA account, so nothing needs filling in):
   ```sql
   insert into public.accounts (user_id, name, type, sender_match)
   select user_id, 'Test', 'bank', 'test.example.com'
   from public.accounts where name = 'BCA';
   ```
6. **Send two fake messages** in Git Bash, within 2 minutes of each other, with your `INGEST_TOKEN`. Same amount, different text, so the second looks like a duplicate of the first:
   ```bash
   API=https://tracker-neon-beta.vercel.app
   read -r -s -p "Ingest token: " INGEST_TOKEN; echo
   curl -s -X POST "$API/ingest" \
     -H "X-Ingest-Token: $INGEST_TOKEN" -H "Content-Type: application/json" \
     -d '{"source":"email","sender":"bank@test.example.com","subject":"Notifikasi Transaksi","body":"Pembayaran Rp 57.000 ke KOPI CONTOH berhasil dari rek 9876543210. Saldo Rp 4.063.500. Ref 88812346"}'; echo
   curl -s -X POST "$API/ingest" \
     -H "X-Ingest-Token: $INGEST_TOKEN" -H "Content-Type: application/json" \
     -d '{"source":"email","sender":"bank@test.example.com","subject":"Bukti Transaksi","body":"Transaksi Rp 57.000 di KOPI CONTOH sukses. Rek 9876543210. Ref 88812399"}'; echo
   unset INGEST_TOKEN
   ```
   Expect `"status":"llm"` for both (`"pending"` means the LLM call failed; part 7 step 6 lists the causes).
7. **Make the other two kinds of review item**, in the SQL editor. The second message becomes a plain possible duplicate (with no sender parsers yet, only the SQL can make one), and a failed message gives you a card to fill in by hand:
   ```sql
   update public.raw_messages set parse_status = 'review'
   where sender = 'bank@test.example.com' and subject = 'Bukti Transaksi';

   insert into public.raw_messages (user_id, source, sender, subject, body, received_at, parse_status, parse_attempts)
   select user_id, 'email', 'bank@test.example.com', 'Gagal dibaca',
          'Pembelian Rp 42.000 di WARUNG CONTOH', now(), 'failed', 3
   from public.accounts where name = 'Test';
   ```
8. **Review** in the installed app (the tab badge shows 3). The queue is newest first:
   - the screen loads, then retries stale messages in the background; nothing should jump or reset while you type;
   - **Couldn't read this message** (open first, "The LLM did not answer after 3 tries"): the original text is shown. Fill in Rp 42.000, a merchant and the Test account, and tap **Confirm** (or Discard, to try that button);
   - **Possible duplicate** (KOPI CONTOH, Rp 57.000, "Two Test emails with the same amount, ... apart"): tap **Keep one**;
   - **Drafted by the LLM** (the first KOPI CONTOH message): "What the LLM saw" shows placeholders like `[AMOUNT_1]` in blue and none of the numbers. Change its category, keep the "Next time..." box ticked, and tap **Confirm**. (Before Keep one, this card also says it looks like a duplicate and offers Keep one instead of Discard: the two messages match each other.)
   - the badge counts down and the screen ends with "Nothing to check."
9. **Home and Activity** show the manual expense and the confirmed KOPI CONTOH row (and the WARUNG CONTOH row if you confirmed it).
10. **Clean up** when done:
    ```sql
    delete from public.transactions where note = 'TEST-5c';
    delete from public.transactions
    where raw_message_id in (select id from public.raw_messages where sender = 'bank@test.example.com');
    delete from public.raw_messages where sender = 'bank@test.example.com';  -- also removes their llm_requests rows
    delete from public.accounts where name = 'Test';
    ```
    Rules saved today from Add (`manual`) and Review (`edit`) stay. To remove them:
    ```sql
    delete from public.merchant_rules
    where created_from in ('manual', 'edit') and created_at > now() - interval '1 day';
    ```

Tell Claude what worked and what looked wrong; step 5c, and with it step 5, of `docs/tasks.md` is then ticked.
