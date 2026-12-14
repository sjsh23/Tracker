# Expense tracker

Personal expense tracker for iPhone: bank and e-wallet receipts arrive through iOS Shortcuts, a FastAPI backend parses them (with a masked free LLM as fallback), Supabase stores them, and a PWA shows spending, a review queue and manual entry.

## Start here

1. Install Claude Code, then open a terminal in this folder and run `claude`.
2. First message: "Read CLAUDE.md and docs/tasks.md, then plan step 1."
3. In parallel, do the receipt audit (step 0 in `docs/tasks.md`).

## Layout

```
CLAUDE.md           instructions Claude Code reads every session
docs/prd.md         product requirements
docs/data-model.md  database schema (source of truth)
docs/tasks.md       build order with done conditions
docs/design/        approved UI (Stitch export, Tailwind theme, tokens)
docs/receipts/      fake sample receipts for parser tests
docs/api.md         API spec
docs/deploy.md      account and hosting setup
backend/            FastAPI app (uv, pytest, ruff)
frontend/           React PWA (Vite, Tailwind)
supabase/           SQL migrations, seed and checks
backend/vercel.json  backend hosting on Vercel (region, function duration, cron)
frontend/vercel.json frontend hosting on Vercel (SPA rewrite)
.github/workflows/  CI: backend checks and frontend build
.env.example        settings and secrets to fill in as .env
```
