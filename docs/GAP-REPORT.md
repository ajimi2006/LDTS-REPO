# Phase A Gap Report

## Audit scope

This report compares the running repository against the attached master prompt and the implementation evidence available in `README.md`, `docs/*.md`, migrations, backend routers/services, and the Playwright journey.

The separately named "original requirements document" was not present as a distinct file or attachment in the workspace. No other requirements document was found outside dependencies. The master prompt is therefore the primary requirements baseline; where it adds known gaps beyond the repository's own documented product scope, those gaps are listed below.

## Baseline verification

| Area | Evidence |
|---|---|
| Existing implementation | FastAPI backend, React 18/TypeScript/Tailwind frontend, PostgreSQL migrations, in-app notifications, audit log, uploads, staff permissions, portal and platform admin |
| Existing tests documented | `docs/TEST-RESULTS.md` records 66 pytest tests and 28 Playwright checks passing |
| Re-verification on 2026-12-18 | `npm test` could not start because the configured local PostgreSQL credentials rejected `postgres` authentication; it reported 66 setup errors, with no test assertion failures executed |
| Existing migration boundary | Only migrations `20260101000001_init.sql` through `20260101000004_supabase_rls.sql` exist |
| Frontend baseline | React 19 is installed despite the master prompt naming React 18; React Router 7 is installed despite React Router 6, and no unit-test tooling is present |

## Gap table

| Requirement | Status | Evidence | Plan |
|---|---|---|---|
| Customers: create/edit/search/profile/status | Done | `backend/app/routers/customers.py`; customer tests in `backend/tests/test_debts.py`; E2E customer journeys | Preserve |
| Debts: create/edit/status/attachments/versioned agreements | Done | `backend/app/routers/debts.py`, `agreements.py`, `schedule.py`; debt tests | Preserve |
| Repayment types: one-time, instalment, flexible | Done | `repayment_agreements` migration and agreement/schedule modules; arrangement tests | Preserve |
| Payments: pending/confirmed/rejected/reversed, concurrency, duplicate protection | Done | `payment_service.py`, `payments.py`, migration constraints; payment tests | Preserve |
| Balance = original minus confirmed payments plus approved adjustments | Done | `debt_balances` view and `debt_service.py`; balance tests | Preserve; never change |
| Debt statuses, overdue calculation and hourly maintenance | Done | `debt_service.py`, maintenance task in `main.py`; overdue tests | Preserve; add shared outbox processing if implemented |
| Dashboard and 8 reports with CSV/PDF export | Done | `dashboard.py`, `reports.py`, `pdf.py`; report tests and E2E export check | Preserve |
| In-app notifications and reminders | Done | `notifications` tables, `notify.py`, `main.py`; notification tests/E2E | Preserve; add external delivery without replacing in-app delivery |
| Append-only audit log | Done | `audit_logs` trigger and audit API/tests | Preserve |
| Settings, staff management and permissions | Done | `misc.py`, staff/settings tests and UI pages | Preserve |
| Customer portal and self-submitted payments | Done | `portal.py`, portal tests and mobile E2E journeys | Preserve |
| Platform admin tenant metadata | Done | `misc.py` admin routes, admin UI and isolation tests | Preserve |
| Secure uploads for local disk/private Supabase bucket | Done | `storage.py`, upload tests, migration 004 private bucket | Preserve |
| Tenant isolation and RLS/no-policies | Done | Composite foreign keys, scoped queries, migration 004, isolation/RLS tests | Preserve; apply to every additive table |
| Password login, generic login error, lockout and JWT cookie/Bearer | Done | `auth.py`, `security.py`, auth tests | Preserve |
| Change password | Done | `POST /api/auth/change-password`; change-password tests | Partial: it changes the password but no `token_version`/session revocation exists |
| Forgot password and password reset | Missing | No reset endpoints or reset-token table; `ASSUMPTIONS.md` explicitly says not implemented | Add hashed single-use token, generic response, rate limit, audit, and session revocation |
| Log out everywhere | Missing | Logout only clears the browser cookie; no session/version state | Add `token_version` or a session table and revoke it atomically |
| TOTP 2FA for owner/admin | Missing | No 2FA schema, endpoints or login second step | Add owner setting and optional enforcement for owner/platform admin, TOTP and recovery codes |
| Recovery codes | Missing | No recovery-code storage or login flow | Add encrypted/hashed recovery codes and one-time use |
| Email verification | Missing | Registration is immediately active; no verification setting/tokens | Add off-by-default setting and verification flow |
| External notification delivery | Missing | README and assumptions identify email/WhatsApp/SMS as not implemented; settings store only flags | Add provider interface/adapters behind a credential-gated configuration |
| Notification outbox and worker | Missing | No `notification_outbox` table or outbox worker | Add migration, idempotent claims/retries/backoff/status/error/timestamps and faster interval |
| Channel consent, opt-out and preferred channel | Missing | Customers have no notification consent/opt-out/preferred-channel fields | Add additive customer consent/preferences and enforce delivery rules |
| Quiet hours and business timezone delivery rules | Missing | Reminder generation uses timezone; no quiet-hours setting or delivery scheduler | Add timezone/quiet-hours checks to the outbox worker |
| Editable notification templates and preview | Missing | No template storage/editor/preview endpoints or UI | Add per-business templates with safe placeholder rendering |
| Portal invitation email delivery | Missing | Invitation route creates link only; README says manual sharing | Add outbox entry for email; preserve manual link sharing |
| Message log and resend failed | Missing | No delivery log screen or resend endpoint | Add owner-only outbox/message screen and audit resend |
| Customer statement PDF/CSV | Missing | No customer statement endpoint/export | Add staff and own-portal statement endpoints with date range and running balance |
| Debt statement/schedule PDF | Missing | Existing receipt and report PDF helpers; no debt/schedule statement | Add PDF using the existing report style |
| Emailable and downloadable statements/receipts | Partial | Payment receipts are downloadable PDF; statements and generic emailing are absent | Reuse PDF helpers and notification outbox |
| Customer CSV import with preview/confirmation/error report | Missing | No import endpoints or UI | Add server validation, preview, transaction commit and downloadable row errors |
| Opening-balance debt import | Missing | No import support | Add only as an explicitly optional and audited import mode |
| Owner export-all-data ZIP | Missing | No ZIP/data-portability endpoint | Add owner-only ZIP/CSV export, rate limit and audit |
| Customer data export | Missing | No customer-specific export endpoint | Add owner-only customer export of profile, debts, payments and adjustments |
| Customer anonymisation/erasure | Missing | No anonymisation endpoint; DELETE customer routes do not exist | Add placeholder anonymisation while retaining financial/audit history |
| Consent records for photos and messaging | Partial | `photo_consent` exists and is checked for uploads | Add auditable consent history and messaging consent/preferred channel/opt-out |
| Retention policy | Missing | No retention settings or implementation note; README only has known limitations | Add documented retention note and owner-visible setting if operationally required |
| Shared PostgreSQL/Redis rate-limit store | Missing | `_hits` is an in-memory deque in `main.py` | Add PostgreSQL by default or configurable Redis; retain test-off switch and existing limits |
| Upload migration script (local disk to Supabase) | Missing | Storage supports both backends, but no migration script and `ASSUMPTIONS.md` says switching does not move files | Add idempotent dry-run migration script |
| Self-hosted web fonts | Missing | `web/index.html` loads Google Fonts directly | Download/license-compatible fonts locally and remove external font CSP/domain use |
| CSP tighten | Partial | CSP exists, but it allows `https:` for fonts and includes Google Fonts; style-src allows `https:` and `'unsafe-inline'` | Remove external font allowances after self-hosting; retain only required existing inline compatibility |
| GitHub Actions CI | Missing | No `.github/workflows` directory | Add install/lint/build/PostgreSQL pytest/E2E/secret scan workflow |
| Docker build/run/health verification | Partial | `Dockerfile` and `render.yaml` exist; `docs/TEST-RESULTS.md` says Docker was not tested | Build/run/test `/api/health` and fix only blockers |
| `/api/health` DB connectivity | Partial | Health route calls `q1("SELECT 1")` and returns `{"ok":true}` | Add status/detail shape only if required; preserve current success shape |
| Structured logging and request IDs | Missing | Basic logging in maintenance/exception handling; no request-ID middleware or structured fields | Add request ID, JSON/text structured logs and PII/secret redaction |
| Vitest + React Testing Library | Missing | No frontend test dependency or test script | Add focused shared UI, payment modal, schedule and auth guard tests |
| Accessibility pass | Partial | Some dialogs/forms use ARIA and keyboard paths, but no formal accessibility suite or audit | Test labels, dialog focus, keyboard navigation, tables and contrast without visual changes |
| Missing UI states/toasts | Partial | Shared UI includes loader/toast/dialog patterns and many pages use them; an exhaustive audit is not documented | Audit each page and add only missing states matching current style |
| Requirement: Python 3.11–3.14 compatible dependency ranges | Missing | `backend/requirements.txt` uses exact pins | Convert to compatible ranges, verify wheels and tests on supported Python versions |
| Existing React framework versions match master prompt | Partial | Product uses React 19/React Router 7 while prompt specifies React 18/Router 6 | Do not downgrade silently; document as platform drift in follow-ups or confirm against original |
| README and docs remain current | Partial | Documentation is thorough but says external delivery/MFA/reset are not implemented | Update docs incrementally per feature and keep TEST-RESULTS on real runs |
| Destructive migration discipline | Done | All existing migrations remain present; no additive migrations beyond 004 | Continue appending numbered migrations only; never alter existing migrations |

## Priority sequence for Phase B

1. Account recovery and login hardening
2. Provider-based notification outbox and delivery
3. Customer statements and debt schedules
4. CSV import/export portability
5. Privacy and data lifecycle
6. Operations, shared rate limiting and deployment checks
7. Frontend unit tests, accessibility and missing UI states
8. CI and final Phase C verification

## Phase B progress — account recovery

- Added migration `20260201000005_auth_recovery.sql` for JWT token versions, password reset tokens and optional 2FA/email-verification settings.
- Added generic forgot-password and single-use 30-minute reset endpoints, with reset/audit and token revocation behavior.
- Added JWT `token_version` checks, change-password revocation and logout-everywhere.
- Added owner TOTP setup, encrypted TOTP secret storage, recovery codes and login second step.
- Added Settings toggles for enforced 2FA and optional email verification. Email verification delivery remains unimplemented until the provider layer exists.
- Frontend build passes.
- Database-backed pytest and E2E verification remain blocked locally by invalid `TEST_DATABASE_URL` credentials for PostgreSQL.

## Phase A blockers/follow-ups

- The original separate requirements document was not available, so a stricter requirement-to-requirement comparison beyond this master prompt could not be completed.
- The repository's live local test database credentials are not currently valid in this environment. Update `backend/.env` or `TEST_DATABASE_URL` to a valid local test PostgreSQL credential before Phase C.
- The current framework versions differ from the master prompt: React 19.3.1 and React Router 7.18.7 are installed. This is existing behavior and must not be silently changed.
- Live Supabase, Docker, external notification providers and live credential sends are not currently verifiable from the repository evidence.

**Phase A stops here. No Phase B code changes have been made.**
