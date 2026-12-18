# LDTS — Loan and Debt Tracking System

A multi-tenant web platform for micro-businesses to record what customers owe, agree repayment arrangements, log payments and monitor balances. One flexible debt engine covers credit sales, service debts, loans and instalment deals.

| | |
|---|---|
| **Frontend** | React 18 · TypeScript · Tailwind CSS 3 · React Router 6 · Recharts · Vite |
| **Backend** | Python 3.11+ (tested on 3.13) · FastAPI · REST · pydantic validation |
| **Database** | **Supabase** (hosted PostgreSQL 15+; tested locally on 16) · plain-SQL migrations in `supabase/migrations` · psycopg 3 with parameterised queries |
| **Auth** | bcrypt password hashes · JWT in an httpOnly cookie (or Bearer) · per-request RBAC |
| **Tests** | pytest (66 API/integration tests) · Playwright browser E2E (28 checks) |

## Run it on your computer (step by step)

**Time needed: about 15 minutes. You need three things installed first:**

| Tool | Check it is installed (type in a terminal) | Get it |
|---|---|---|
| Node.js 20 or newer | `node -v` | https://nodejs.org (choose "LTS") |
| Python 3.11 or newer | `python --version` (or `python3 --version`) | https://www.python.org/downloads/ — on Windows tick **"Add Python to PATH"** |
| A free Supabase account | — | https://supabase.com |

*"Terminal" = Terminal (Mac), or PowerShell / Command Prompt (Windows), or the terminal inside VS Code (menu Terminal → New Terminal).*

### Step 1 — Open the project folder
Unzip `ldts-project.zip`, open the `ldts` folder in VS Code (File → Open Folder), then open a terminal there. Every command below is typed in that terminal, in the `ldts` folder.

### Step 2 — Install everything (once)
```
npm run install:all
```
This creates a Python environment, installs the Python and web packages, and creates the file `backend/.env` for you. Wait until it prints "Setup finished". (It can take a few minutes.)

### Step 3 — Create the database on Supabase (once)
1. On supabase.com click **New project**. Pick any name and region. **Write down the Database Password you choose** — you cannot see it again later (you can reset it, though).
2. Wait ~2 minutes until the project is ready.
3. Click the **Connect** button at the top of the project page → choose **Session pooler** → copy the long string that starts with `postgresql://`.
4. In VS Code open **`backend/.env`**. Find the line starting with `DATABASE_URL=` and replace it with the string you copied. Replace `[YOUR-PASSWORD]` (including the square brackets) with your real database password.
   * If your password contains characters like `@ : / # ?` replace them: `@`→`%40`, `:`→`%3A`, `/`→`%2F`, `#`→`%23`, `?`→`%3F`. (Easiest: reset the Supabase password to letters and numbers only.)
5. Save the file. You do **not** need to touch any other line to run locally.

### Step 4 — Create the tables and demo data (once)
```
npm run migrate
npm run seed
```
`migrate` should print `applied 2026…` four times. `seed` adds demo businesses, customers and payments (it prints "Seeded demo data").

### Step 5 — Start the app (two terminals)
Terminal 1 (backend):
```
npm run dev:server
```
Wait for `Application startup complete`. **Leave it running.**

Open a second terminal (the **+** button in the VS Code terminal panel), and type:
```
npm run dev:web
```

### Step 6 — Open it
Go to **http://localhost:5173** in your browser and sign in with `owner@demo-store.test` / `Demo1234` (more accounts below). To stop, press `Ctrl+C` in each terminal. Next time you only need **Step 5**.

### If something goes wrong

| What you see | What it means / what to do |
|---|---|
| `'node' is not recognized` / `command not found: node` | Node.js is not installed (or restart the terminal after installing it). |
| `Python 3.11+ was not found` | Install Python; on Windows tick "Add Python to PATH", then close and reopen the terminal. |
| `Python environment not found` | You skipped Step 2: run `npm run install:all`. |
| `password authentication failed` | Wrong password in `DATABASE_URL`. Reset it in Supabase (Project Settings → Database) and paste again. |
| `could not translate host name` / `Network is unreachable` / `timeout` | You used the *Direct connection* string. Use the **Session pooler** string (Step 3.3). |
| `invalid ... port` / `invalid integer` / weird parse error | Your password has special characters — URL-encode them (Step 3.4). |
| `Address already in use` | Something else uses port 4000 (or 5173). Close the other program, or restart your computer. |
| The page loads but says it cannot reach the server | Terminal 1 (`npm run dev:server`) is not running or showed an error — read it. |
| `npm run seed` says "already present" | Fine: demo data is already there. |

*Seeing different errors? Copy the last 10 lines of the terminal and ask for help.*

### Want to try it without Supabase first?
Any normal PostgreSQL 14+ on your own computer works too: create an empty database (`createdb ldts`) and set `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ldts` in `backend/.env`. The remaining steps are identical.

> **Tests:** `npm test` needs a *local* PostgreSQL database named `ldts_test` (it erases and rebuilds that database on every run). Never point it at Supabase. You do not need it just to use the app.

### Demo accounts (password for all: `Demo1234`)

| Role | Email | Notes |
|---|---|---|
| Business owner | `owner@demo-store.test` | "Rahman Laptops & Groceries" — scenarios A–E seeded |
| Employee | `staff@demo-store.test` | Limited permissions (no confirm/reverse, no reports) |
| Customer (portal) | `aminah@customer.test` | Laptop instalment customer; has a pending payment submission |
| Second business owner | `owner@other-shop.test` | "Tan Services" — used to demonstrate data isolation |
| Platform admin | `admin@ldts.test` | `/admin` — tenant metadata only, no financial data |

`npm run seed` is safe to re-run (it skips when demo data exists). Do not seed a real production database.

## Scripts

| Command | Purpose |
|---|---|
| `npm run test` | pytest API/integration tests (resets the `TEST_DATABASE_URL` schema — **local test DB only, never Supabase production**) |
| `npm run e2e` | Browser tests on a throw-away seeded DB. Needs `npm run build` first, a local Postgres (`PG_ADMIN_URL`) and Playwright with Chromium (`PLAYWRIGHT_RESOLVE_FROM=<path>/x.js` if installed globally) |
| `npm run build` | Build the web app (`web/dist`) |
| `npm start` | Run the API; it also serves `web/dist` and applies pending migrations |
| `npm run migrate` | Apply pending migrations (uses `MIGRATION_DATABASE_URL` if set) |

## Project structure

```
ldts/
├── supabase/migrations/       20260101000001_init · …02_agreement_baseline · …03_open_instalments · …04_supabase_rls (SQL, applied in order)
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app, security headers, CSRF, rate limits, SPA serving, hourly maintenance job
│   │   ├── config.py          Env configuration (fails fast in production without JWT_SECRET)
│   │   ├── db.py · migrate.py · seed.py
│   │   ├── debt_service.py    balances/status/reminders · payment_service.py · agreements.py · schedule.py
│   │   ├── security.py · permissions.py · audit.py · notify.py · storage.py (disk / Supabase) · pdf.py · errors.py · schemas.py
│   │   └── routers/           auth · customers · debts · payments · dashboard · reports · portal · misc (staff, settings, audit, notifications, admin)
│   ├── tests/                 66 pytest tests
│   └── requirements.txt
├── web/src/                   React app (unchanged API contract)
├── e2e/                       Playwright journey + responsive checks
├── docs/                      API · DATABASE · SECURITY · ASSUMPTIONS · SUPABASE · TEST-RESULTS · DEPLOYMENT
├── Dockerfile · render.yaml
└── README.md
```

## How the key rules are implemented

* **Balance** = `original − Σ confirmed payments + Σ approved adjustments`, computed **only in PostgreSQL** (the `debt_balances` view). The frontend never calculates money.
* **Pending payments** are stored but excluded from the view's `balance` until confirmed.
* **Status** (`unpaid / partially_paid / paid / overdue`) is derived by `sync_statuses()` after every change and on reads/hourly. `pending / cancelled / written_off` are manual states. A debt is *overdue* when its due date has passed or instalments due so far exceed payments made, and a balance remains.
* **Payments** run in a DB transaction that locks the debt row (`SELECT … FOR UPDATE`), so concurrent payments cannot overpay. Duplicates are blocked by idempotency keys (unique index) and a short-window duplicate guard.
* **Reversals / rejections** change status and keep the row and reason; nothing financial is deleted. `audit_logs` is protected by a trigger that rejects `UPDATE`/`DELETE`.
* **Tenant isolation**: every tenant table carries `business_id`; composite foreign keys (e.g. `FOREIGN KEY (debt_id, business_id)`) make cross-tenant links impossible at the database level, and every query is scoped by the business resolved from the caller's membership.
* **Agreements are versioned.** Changing one supersedes the old version (kept, with reason) and the new schedule covers the remaining balance.
* **No invented finance**: no interest, late fee or penalty is ever added automatically. Adjustments are owner-only and disabled until enabled in Settings.

## Not included / needs external credentials

WhatsApp, SMS and email delivery are **not implemented** (they need provider accounts). The Settings page says so; notifications are in-app only. Customer invitation links are displayed for the business to share manually. The app has **not been run against a live Supabase project** — follow the checklist in `docs/SUPABASE.md` on first setup. See `docs/ASSUMPTIONS.md` for known limitations.
