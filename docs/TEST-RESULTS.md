# Test results

## Phase B verification — 2026-12-18

`npm run build` — PASS. The web application compiled successfully after password recovery and TOTP UI changes.

`python -m py_compile backend/app/routers/auth.py backend/app/routers/misc.py backend/app/security.py` — PASS.

`npm test` — BLOCKED by local environment, not by an assertion failure. The configured `TEST_DATABASE_URL` points to local PostgreSQL, but the server rejects the `postgres` password:

```
psycopg.OperationalError: FATAL: password authentication failed for user "postgres"
```

As a result, all pytest cases currently stop at session setup. No test result may be claimed as passing for this run. The existing 66-test baseline remains documented below from the earlier verified run.

Run on 2026-12-17 · PostgreSQL 16.15 (local) · Python 3.13 · FastAPI 0.115.6 · psycopg 3.2.3

> **Not covered:** nothing here ran against a live Supabase project (no credentials were available in the build environment). The database layer is verified on plain PostgreSQL 16, which is what Supabase runs; the Supabase Storage adapter is verified against a mocked HTTP server. See `docs/SUPABASE.md` for the first-run checklist on your own project.

## API / integration tests (pytest, real PostgreSQL)

`npm test` (or `cd backend && .venv/bin/python -m pytest`) — the test schema is dropped and rebuilt from `supabase/migrations` before the run.

```
✓ [auth] TestRegistration > test_registers_owner_with_defaults
✓ [auth] TestRegistration > test_stores_bcrypt_hash
✓ [auth] TestRegistration > test_rejects_duplicate_weak_and_invalid
✓ [auth] TestLogin > test_login_session_logout
✓ [auth] TestLogin > test_generic_message_for_bad_credentials
✓ [auth] TestLogin > test_locks_after_five_failures
✓ [auth] TestLogin > test_protected_routes_and_tampered_tokens
✓ [auth] TestLogin > test_csrf_header_for_cookie_writes
✓ [auth] TestLogin > test_disabled_users_lose_access_immediately
✓ [auth] TestLogin > test_change_password_needs_current
✓ [auth] TestPermissions > test_staff_only_do_what_owner_allows
✓ [auth] TestPermissions > test_permission_changes_immediate_and_audited
✓ [auth] TestPermissions > test_rejects_unknown_permission
✓ [auth] TestPermissions > test_confirm_and_reverse_need_own_permissions
✓ [auth] TestPermissions > test_only_owner_writes_off_or_manages_categories
✓ [auth] TestIsolation > test_business_b_cannot_touch_business_a
✓ [auth] TestIsolation > test_platform_admin_metadata_only
✓ [debts] TestCustomers > test_crud_search_sort_paginate
✓ [debts] TestCustomers > test_profile_totals
✓ [debts] TestCustomers > test_blocked_customer_gets_no_debts
✓ [debts] TestArrangements > test_every_default_category_and_custom
✓ [debts] TestArrangements > test_one_time
✓ [debts] TestArrangements > test_instalments_sum_exactly
✓ [debts] TestArrangements > test_month_end_clamp
✓ [debts] TestArrangements > test_flexible
✓ [debts] TestArrangements > test_modify_keeps_history_schedules_remaining
✓ [debts] TestArrangements > test_no_invented_interest_or_fees
✓ [debts] TestPayments > test_partial_then_full
✓ [debts] TestPayments > test_validation
✓ [debts] TestPayments > test_pending_does_not_reduce_balance
✓ [debts] TestPayments > test_reject_needs_reason
✓ [debts] TestPayments > test_reversal
✓ [debts] TestPayments > test_backend_is_source_of_truth
✓ [debts] TestPayments > test_balance_formula_and_opt_in_adjustments
✓ [debts] TestPayments > test_lifecycle
✓ [debts] TestDuplicatesAndConcurrency > test_idempotency_replay
✓ [debts] TestDuplicatesAndConcurrency > test_simultaneous_same_key_single_payment
✓ [debts] TestDuplicatesAndConcurrency > test_double_click_flagged
✓ [debts] TestDuplicatesAndConcurrency > test_concurrent_cannot_overpay
✓ [debts] TestOverdue > test_one_time_overdue_flow
✓ [debts] TestOverdue > test_instalment_overdue_only_when_behind
✓ [debts] TestOverdue > test_pending_does_not_cure_overdue_reversal_retriggers
✓ [debts] TestOverdue > test_reminders_created_once
✓ [debts] TestNotifications > test_events_and_per_user_read_state
✓ [debts] TestUploads > test_proof_upload_rules
✓ [debts] TestUploads > test_customer_photo
✓ [debts] TestUploads > test_debt_documents
✓ [debts] TestAudit > test_append_only
✓ [portal_reports] TestPortal > test_invitation_single_use_expiry_hash_only
✓ [portal_reports] TestPortal > test_no_account_takeover_via_invitation
✓ [portal_reports] TestPortal > test_customers_see_only_their_own_records
✓ [portal_reports] TestPortal > test_customer_notifications
✓ [portal_reports] TestPortal > test_customer_submitted_payment_flow
✓ [portal_reports] TestPortal > test_blocked_and_pending_hidden
✓ [portal_reports] TestPortal > test_profile_limited_and_audited
✓ [portal_reports] TestReports > test_every_report_consistent
✓ [portal_reports] TestReports > test_filters
✓ [portal_reports] TestReports > test_csv_and_pdf_exports
✓ [portal_reports] TestReports > test_permissions
✓ [portal_reports] TestReports > test_dashboard_range
✓ [portal_reports] TestSettings > test_owner_configures
✓ [portal_reports] TestUpcoming > test_only_what_is_still_owed
✓ [supabase] test_uploads_go_to_private_supabase_bucket
✓ [supabase] test_storage_outage_is_a_clean_error
✓ [supabase] test_rls_enabled_on_every_public_table
✓ [supabase] test_migrations_are_recorded_and_idempotent

66 passed
```

The 62 tests ported from the Node version all pass unchanged in behaviour; 4 Supabase-specific tests were added (private-bucket upload/download via the Storage REST adapter, clean error on storage outage, RLS enabled on every public table with no policies, idempotent migrations).

## Browser end-to-end (Playwright + Chromium against the Python server)

`npm run e2e` — fresh seeded database, `uvicorn` on port 4100.

```
PASS owner lands on dashboard with real figures
PASS customers list searches and opens profile
PASS add customer via form (validation then success)
PASS create instalment debt for the new customer
PASS record partial payment -> balance 700 + status partially paid
PASS reverse payment needs reason and restores balance
PASS over-balance payment is rejected with a clear message
PASS debts list filters overdue
PASS payments page shows the pending customer submission and owner can confirm
PASS reports render, filter and export CSV
PASS notification centre lists items and marks all read
PASS audit history and team pages load
PASS sign out returns to login and protects /app
PASS no console/page errors on desktop journey
PASS staff nav hides owner-only areas and API blocks direct access
PASS customer portal home (mobile) shows own balance only
PASS portal has no horizontal overflow on phone
PASS portal debt detail, schedule and payment submission (pending)
PASS customer cannot open staff pages
PASS no console/page errors in portal
PASS owner app has no horizontal page overflow at phone width
PASS phone: mobile menu opens and navigates
PASS owner app has no horizontal page overflow at tablet width
PASS tablet: mobile menu opens and navigates
PASS landing, login, register render without overflow on phone
PASS registration flow creates a business and opens an empty dashboard
PASS wrong password shows an error, not a crash
PASS platform admin sees tenants metadata but no financial data

28 passed, 0 failed
```

## Production start check

* `APP_ENV=production` without `JWT_SECRET` → refuses to start (`RuntimeError: JWT_SECRET must be set in production`).
* With a secret: `/api/health` → `{"ok":true}`; web app and deep links served; unknown `/api/*` → 404 JSON; API docs disabled; CSP, HSTS and `nosniff` headers present.
* Migrations apply on start; a database created by the earlier Node version (migrations recorded as `001_init.sql`…) upgrades cleanly.

## Not tested

* A live Supabase project (connection pooler, Storage bucket creation, RLS on Supabase's managed roles).
* The Docker image build and Render blueprint (no Docker daemon in the build environment).
* WhatsApp / SMS / email delivery — not implemented (needs provider accounts).
