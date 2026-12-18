# LDTS Performance Diagnosis Report

Date: 2026-12-18
Mode: read-only diagnosis only

## Summary

**The measured remote database round trip is the dominant confirmed problem.** The configured Supabase pooler is in `eu-west-1`, while the user is in Malaysia. Direct `SELECT 1` calls were highly unstable: 4.116 s minimum, 7.523 s median, 114.231 s maximum. Reused pooled connections were faster but still slow: 0.706 s minimum, 1.320 s median, 15.707 s maximum. A first direct query took 2.704 s.

This means application code is not the only issue: every extra SQL round trip multiplies a 1–7 second network cost. The dashboard has a large SQL fan-out and should be treated as the highest-value code target after the hosting-region/network issue is resolved.

No application file, migration, dependency, `.env`, or database state was intentionally changed. The only files created are under `perf/`.

## 1. Database latency

Connection string host: `aws-0-eu-west-1.pooler.supabase.com`

| Measurement | Min | Median | Max |
|---|---:|---:|---:|
| 20 direct `SELECT 1` calls (fresh connection each time), excluding first | 4.117 s | 7.523 s | 114.231 s |
| 10 reused pooled `SELECT 1` calls | 0.706 s | 1.320 s | 15.707 s |

The first direct call, separate from the 20-call sample, took 2.704 s. Because the pooler is in Europe and Malaysia is far from Europe, this evidence confirms a potentially major region/hosting-distance problem. The closest typical Supabase region for Malaysia is `ap-southeast-1` (Singapore), but moving a project is an owner action and was not performed.

The large max values and high variability may also indicate Supabase free-plan sleeping/pausing or degraded network/pooler connectivity. This cannot be confirmed from read-only connection-string evidence or `SELECT 1` alone.

### Pool check

`backend/app/db.py` is configured with:

- `min_size=1`
- `max_size=10`
- pool created once as a module-level singleton
- `prepare_threshold=None`, which is compatible with a Supabase transaction pooler
- pool startup `wait=True`, timeout 15 seconds
- pool connection timeout 15 seconds

The pool keeps connections warm after initial creation. No evidence showed a new connection per query for steady-state pooled calls. The first request after startup can still pay pool establishment and remote database latency. The health endpoint with the reused pool measured 0.894 s to 8.226 s across startup/repeated calls, consistent with unstable remote latency and not a pool-exhaustion signal.

## 2. Per-request SQL fan-out

The following counts are static code evidence plus the authentication path. They are baseline query counts, not measured live endpoint timings; live page timing could not be completed because no authenticated browser session was available and Playwright is not installed in this checkout.

| Page/API | SQL round trips on normal path | Evidence |
|---|---:|---|
| `GET /api/auth/me` | 3 | 1 user query + 2 context queries |
| Dashboard | Baseline 14, plus status/reminder notification writes | 2 auth queries, 1 `sync_statuses` select, 1 reminder select, 10 dashboard data queries |
| Customers list | 5 | 2 auth, 1 sync status, count, rows |
| Customer detail | 6 | 2 auth, 1 sync status, customer, debts, payments |
| Debts list | 5 | 2 auth, 1 sync status, count, rows |
| Debt detail | 8–10 | 2 auth, 1 sync status, main debt, agreement list, schedule if present, payments, adjustments, attachments |
| Payments list | 4 | 2 auth, count, rows |
| Reports | 4 minimum per request | 2 auth, sync status, business metadata, plus report query |
| Portal summary | 6 minimum | Auth path: portal customer lookup may add queries; then sync status, reminders, totals, upcoming, business, unread |
| Portal debts | 3 minimum | customer lookup + sync status + debts query |
| Notifications, staff, settings, audit | 3–5 typical | auth/user/membership plus endpoint queries |

The dashboard and detail pages can have much more than these baseline counts when `sync_statuses()` changes overdue debts: each status update and each overdue dedupe notification is an additional SQL call.

The static read code also shows:

- Lists intentionally use count + data, which is two round trips.
- Dashboard uses 10 separate data queries.
- Customer detail makes three separate data queries after auth/status refresh.
- Debt detail loads many related datasets independently.
- Most dashboard/list/detail reads call `sync_statuses()`.
- Some dashboard/portal reads also call `generate_reminders()`.

## 3. `sync_statuses()` / `generate_reminders()`

**Confirmed as excessive and potentially multiplicative.**

Evidence:

- `sync_statuses()` begins with a select joining `debt_balances` and the debts table for the business or debt.
- It loops through changed rows and performs an UPDATE plus notification writes.
- `generate_reminders()` performs a separate open-instalments select and loops through notifications.
- Dashboard, customers list/detail, debts list/detail, reports and portal summary/debt reads call these helpers.
- Dashboard calls both helpers on every read.
- The remote median for a round trip is already 1.320 s pooled, so both helpers can dominate even before the 10 dashboard data queries.

Status correctness must be preserved. Safe proposals are:

1. Use a cheap short-interval per-business status/reminder cache or throttle, and keep mandatory writes immediate.
2. Run status synchronization immediately after writes that change balances/status.
3. Keep the existing hourly maintenance job as the fallback.
4. Remove `generate_reminders()` from all read paths, relying on the maintenance job plus write-time overdue checks.

## 4. Authentication

**Confirmed that staff/business calls perform 2 database round trips for auth, plus the portal has extra account lookup.**

- `get_user()` performs a user-row SQL query on every request.
- `get_ctx()` performs a separate membership plus business-status query.
- `sign_token()` performs a token-version lookup after password/session operations, but not on every authenticated API call.
- `/auth/me` has no context dependency, but performs its own user lookup plus 2 context-list queries.
- Immediate disabled-user and changed-permission guarantees currently depend on these database reads.

Proposals:

1. Merge user and membership lookup into one query only for business endpoints.
2. Add a dedicated user-only dependency for `/auth/me`, avoiding the membership query.
3. Do not cache membership broadly. If caching is proposed, use seconds-long TTL plus explicit invalidation on staff/status changes and permission changes.
4. Existing tests prove immediate permission/user revocation and must remain unchanged.

## 5. Frontend

### Route loading and caching

`App.tsx` uses `React.lazy`, so route chunks are split. However:

- `/auth/me` runs once in `AuthProvider` and is not a cached/stale-while-revalidate result.
- `useLoad` refetches on mount/dependency change and holds no cross-navigation cache.
- Page navigation remounting triggers a new API call.
- There is no dedupe/cache layer in `api.ts`.
- Some detail pages request multiple datasets in separate `useLoad` calls.
- React 19 StrictMode can increase development-only mount/refetch behavior.

These are confirmed code causes of repeated requests, but the actual navigation delay is not separable from database latency in this environment.

### Bundles

Existing production assets show:

| Asset | Size |
|---|---:|
| `PieChart-*.js` | 406.1 KB |
| `index-*.js` | 291.7 KB |
| `Reports-*.js` | 30.8 KB |
| `Dashboard-*.js` | 32.5 KB |
| `CSS` | 25.8 KB |

The Recharts PieChart chunk is large. Static evidence confirms that chart code is likely a large route-independent dependency. Proposed fix: verify a route-level import boundary and lazy-load the chart library only in chart-bearing pages.

### Dev vs production HTML timing

Read-only HTTP timing measured:

| Target | HTML response |
|---|---:|
| Vite dev `/` | 91.7 ms |
| Vite dev `/login` | 130.6 ms |
| FastAPI/production SPA `/login` | 299.3 ms |

These measurements cover server HTML only, not a full browser paint or network module waterfall. They do not show production being slower than Vite; browser Playwright validation was unavailable because Playwright is not installed in this checkout.

The dev entry module response was 2,717 bytes. The Vite server itself was local and fast, so dev-server startup HTML is not the measured remote database bottleneck.

## 6. Heavy views and missing indexes

Not directly measured on a realistic scratch volume.

Static evidence:

- `debt_balances` contains correlated subqueries for every payment status and adjustment status in the view.
- `open_instalments` uses window functions and joins `debt_balances`, repayments and agreements.
- Existing migration 001 has key indexes for debts, customers, payments and notifications but no `pg_trgm` search indexes.
- Dashboard and list queries join `debt_balances` and filter by business.
- Existing indexes include `(business_id,status)`, `(business_id,due_date)`, and payment `(debt_id,status)`.

This means no missing-index claim can be made yet.

### Scratch benchmark status

A scratch local PostgreSQL benchmark could not be safely run because the local `postgres` credentials in this environment were rejected. No scratch database was created, seeded or dropped. Supabase and its data were not used for EXPLAIN ANALYZE or data seeding.

## 7. PDFs and reports

Reports and PDF generation run synchronously in the FastAPI request thread/process path:

- CSV generation is in memory.
- PDF generation uses ReportLab before returning the response.
- Large report datasets may block the worker but no live dataset size or generation duration was measured.

No evidence currently proves PDF/report generation is a major page-navigation bottleneck. Browser navigation to reports could not be authenticated, so report timing remains unverified.

## 8. Windows/dev-only factors

- Vite and uvicorn were able to serve locally in about 92–299 ms for HTML.
- No antivirus, OneDrive, file-watcher, or CPU data was measured.
- The project is under `C:\Users\Admin\Downloads`, not OneDrive in the evidence available.
- `uvicorn --reload` can add file-system watcher overhead, but no live reload trace was measured.

## 9. Free-plan sleeping

Not confirmed. The huge variability and repeated first/steady calls may indicate a sleeping/idle instance or network/pooler problem, but the Supabase dashboard is required to verify service plan and pausing behavior.

## Hypothesis status

| Hypothesis | Status | Evidence | Proposed fix |
|---|---|---|---|
| Remote round trips dominate | **Confirmed** | Pooled `SELECT 1` median 1.320 s | Move/host API in closest region or move database to Singapore |
| Too many sequential SQL calls | **Confirmed** | Dashboard baseline 14 SQL calls; customer/debt detail fan-out | Combine dashboard data and auth queries; parallelize only independent SQL without changing response shape |
| Sync/reminder reads repeat work | **Confirmed** | Called on dashboard/list/detail/portal reads | Write-time refresh, short interval/throttle, hourly fallback; skip reminders on reads |
| Auth does 2 SQL queries | **Confirmed** | `get_user()` + `get_ctx()` | Merge business auth query; dedicated user dependency; no unsafe broad cache |
| Pool connection handling | **Not confirmed slow** | Pool min 1/max 10, kept warm, `prepare_threshold=None` | Warm pool already at startup, but startup warm-up is important; keep pool settings |
| Missing indexes | **Not measured** | Existing indexes and views found; scratch EXPLAIN blocked | Run EXPLAIN only on scratch data; add no speculative index |
| Heavy views | **Not measured** | Correlated sums/window view structure found | EXPLAIN first; only paginate/filter before joining if measurements show it |
| Reports/PDF blocking | **Not measured** | Synchronous code, no volume/time evidence | Do not change until report generation timing is measured |
| Frontend cache/refetch | **Confirmed code issue** | `useLoad` no cross-navigation cache; no request dedupe | Add stale-while-revalidate/deduplication with revalidation and no stale auth data |
| Large bundle | **Confirmed** | PieChart chunk 406.1 KB | Route/chart lazy boundary if measured as browser bottleneck |
| Page waterfall | **Confirmed structurally** | Separate detail-page `useLoad` calls | Fetch independent detail datasets in parallel or combine when a round trip dominates |
| Debounce search | **Confirmed implementation absence** | Customer/debt list likely use direct search state; useDebounced exists but search could call it only if wired | Verify and preserve existing debounce if already wired |
| Free-plan pause | **Not confirmed** | Extreme variability, 114 s direct max | Check Supabase dashboard; keep first health/pool timing evidence |

## Proposed fixes, ordered by measured impact

| Proposal | Location | Expected gain | Risk |
|---|---|---|---|
| Move Supabase project to Singapore or host API in the database region | Infrastructure | Remove 1–7 s+ remote round trips per query if current region is the bottleneck | Migration/connection/DNS changes; perform only by owner; temporary downtime possible |
| Reduce dashboard to 4 or fewer round trips | `dashboard.py` | Large gain; dashboard has 14 baseline calls | Response shape must remain exact; no stale status |
| Merge `get_user` + `get_ctx` where appropriate | `security.py` | Remove 1–2 high-cost round trips per API call | Must preserve immediate disabled/permission changes |
| Throttle status/reminder refresh | `debt_service.py` + maintenance | Avoid repeated sync/reminder SQL on reads | Status must remain immediate after writes |
| Combine independent detail queries or fetch them in parallel | Customer/debt/portal endpoints and React pages | Fewer latency steps; no more than few ms locally but 1.3 s+ per remote step | Shape and transaction safety must stay identical |
| Stale-while-revalidate page cache | Frontend `api.ts` / `hooks.ts` | Instant cached navigation plus background refresh | Must not cache unauthorized or changed permission data; auth uncacheable |
| Route-level/lazy chart split | `Dashboard.tsx`, `Reports.tsx`, Recharts imports | Reduce 406 KB chart payload from unrelated routes | Requires browser re-measurement |
| Warm/verify pool startup | `db.py` / server startup | Avoid avoidable first-request pool setup | Pooler/session semantics and transaction pooler behavior must stay unchanged |
| Add indexes only after scratch EXPLAIN | New additive migration | Unknown until measured | Low if only used indexes; migration 004 RLS not affected |
| Do not change PDF/report code yet | `pdf.py`, `reports.py` | No speculative gain | Unknown, need page/report volume evidence |

## Not verified

- Authenticated page navigation and Network timing
- `EXPLAIN ANALYZE` with 5,000 customers, 20,000 debts and 60,000 payments
- Supabase free-plan paused/sleeping state
- Production-browser page load versus Vite browser load
- Real Playwright click-through
- Report/PDF generation timing
- Live page bundle module waterfall

## Limitations

The remote database latency script used read-only `SELECT 1` calls. It did not alter application data or schema. The running server was started in test/lifespan mode without migrations or maintenance. No login was performed. The browser check could not run because Playwright is not locally installed.
