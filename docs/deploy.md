# Deploy

Account and hosting setup, done once by you (Josh). Work top to bottom: each part uses values from the one before. Keep the values in your password manager as you go; they all end up in `.env`, Render or Cloudflare, never in git.

| Part | You end up with |
| --- | --- |
| 1. Supabase | Database with the schema and seed, your user, keys |
| 2. Local `.env` | The backend runs against Supabase on your laptop |
| 3. GitHub | Code at `github.com/sjsh23/Tracker`, CI running |
| 4. Render | Backend at `https://<name>.onrender.com` |
| 5. Cloudflare Pages | Frontend at `https://<name>.pages.dev` |
| 6. Connect them | The hosted Home shows "Server online" |

## 1. Supabase

1. **Create the project.** supabase.com > New project.
   - Region: **Southeast Asia (Singapore)**, the closest to you and to Render's Singapore servers.
   - Database password: letters and digits only (other characters would need URL-encoding in `DATABASE_URL`). Save it.
2. **Copy three values.**
   - `SUPABASE_URL`: Project Settings > Data API > Project URL (`https://<ref>.supabase.co`).
   - `SUPABASE_PUBLISHABLE_KEY`: Project Settings > API Keys > the publishable key (`sb_publishable_...`). If the page only shows legacy keys, click "Create new API keys" first.
   - `DATABASE_URL`: the **Connect** button at the top of the dashboard > **Session pooler** > the URI. Put your database password in place of `[YOUR-PASSWORD]`. Use the session pooler, not "Direct connection": the direct one is IPv6 only, and Render only has IPv4.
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
3. Generate `INGEST_TOKEN`:
   ```
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
4. Leave the Groq and masking values as they are for now (step 4 and 5 fill them in), and keep `LLM_ENABLED=false` until then.
5. Check the database from `backend/`:
   ```
   uv run python -m scripts.check_db
   ```
   It should end with `OK` (10 tables with row-level security, 2 claim functions, your user, 7 categories, 4 accounts, 5 budgets this month).

## 3. GitHub

The repo `sjsh23/Tracker` exists. Check that it is **Private** (Settings > General > Danger Zone shows "Change visibility"). Claude pushes `main`; the first push opens a GitHub sign-in window from Git Credential Manager. Afterwards the **Actions** tab should show a green "CI" run (backend lint and tests, frontend build).

## 4. Render (backend)

1. render.com > sign up with GitHub > allow Render to see `sjsh23/Tracker` only.
2. Dashboard > New > **Blueprint** > pick the repo. Render reads `render.yaml`: one free web service, `tracker-backend`, in Singapore.
3. It asks for the secret values. Enter:

   | Key | Value |
   | --- | --- |
   | `DATABASE_URL` | From part 1 |
   | `SUPABASE_URL` | From part 1 |
   | `SUPABASE_PUBLISHABLE_KEY` | From part 1 |
   | `OWNER_USER_ID` | Your User UID |
   | `INGEST_TOKEN` | The same value as in `.env` |
   | `FRONTEND_ORIGINS` | `http://localhost:5173` for now (part 6 adds the real one) |

   If part 1 step 6 said `auth_server`, change `SUPABASE_JWT_VERIFY` under the service's Environment tab too.
4. Apply. The first build takes a few minutes. Then open `https://<name>.onrender.com/health`: it should show `{"status":"ok"}`.

The free plan sleeps after 15 minutes without requests and takes about a minute to wake up. Render discourages keep-alive pings; the paid plan is the fix if it becomes a problem.

## 5. Cloudflare Pages (frontend)

1. dash.cloudflare.com > Workers & Pages > Create > **Pages** tab > Connect to Git > pick `sjsh23/Tracker`. (If the screen offers a Worker, look for the Pages option instead.)
2. Build settings:

   | Setting | Value |
   | --- | --- |
   | Framework preset | None |
   | Root directory | `frontend` |
   | Build command | `npm run build` |
   | Build output directory | `dist` |

3. Environment variables (Production):

   | Name | Value |
   | --- | --- |
   | `NODE_VERSION` | `22` |
   | `VITE_API_BASE_URL` | Your Render URL, no trailing slash |
   | `VITE_SUPABASE_URL` | From part 1 |
   | `VITE_SUPABASE_PUBLISHABLE_KEY` | From part 1 |

4. Save and deploy. You get `https://<name>.pages.dev`.

## 6. Connect them

1. Render > `tracker-backend` > Environment: set `FRONTEND_ORIGINS` to `https://<name>.pages.dev,http://localhost:5173` (no trailing slash). Render redeploys by itself.
2. Open `https://<name>.pages.dev` on your phone or laptop. The placeholder Home shows the month, "Spent this month Rp 0" and **Server online**. "Waking the server" for up to a minute is normal after idle time. "Server unreachable" usually means a typo in `VITE_API_BASE_URL` or `FRONTEND_ORIGINS`.

Send Claude the Render and pages.dev URLs and the `check_db` output; step 3 of `docs/tasks.md` is then checked and ticked.
