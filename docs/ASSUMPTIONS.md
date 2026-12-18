# Assumptions, configurable rules and known limitations

## Business rules that are configurable (not hard-coded)
| Rule | Where | Default |
|---|---|---|
| Staff payments need owner confirmation | Settings | off (confirmed immediately) |
| Customers may submit payment details | Settings | on (always *pending* until confirmed) |
| Adjustments (discount/fee/correction) | Settings | **off**. Owner only, with reason. No interest/late fee/penalty is ever automatic |
| Payment methods | Settings | cash, bank_transfer, e_wallet (add any) |
| Reminder lead time | Settings | 3 days |
| Reference prefix | Settings | `TX` (→ `TX-2026-00001`, payments `TX-PAY-2026-00001`) |
| Debt categories | Settings | six defaults, owner can add/deactivate |
| Employee permissions | Team page | default set: customers view/create/edit, debts view/create, payments view/record |
| Currency / timezone | Registration / `BUSINESS_TIMEZONE` | MYR / Asia/Kuala_Lumpur |

## Assumptions made (confirm after the client interview)
1. **Overdue**: a debt is overdue when its due date has passed with a balance remaining, or (instalments) when instalments due so far exceed payments made. Flexible debts are overdue only if an agreed final date was set.
2. **Payment allocation**: payments settle the oldest instalment first.
3. **Overpayment** is rejected (no credit balances / refunds).
4. A debt's **amount cannot be edited**; use an owner adjustment instead. Debts with confirmed payments cannot be cancelled (reverse payments or write off).
5. **Re-arranging** a debt schedules only the remaining balance.
6. **Pending debts** (goods not yet handed over) accept no payments and are hidden from the customer.
7. Customers are identified by phone/email only; no ID-number collection (data minimisation).
8. Staff-created accounts get a temporary password set by the owner.

## Needs external provider credentials (not implemented)
* WhatsApp, SMS and e-mail delivery (notifications are in-app only; settings show the flags as off).
* E-mailing customer invitations (the owner copies the link and sends it).
* Password-reset e-mail delivery: the secure token flow and UI exist, but no real provider delivery is implemented. Live password reset URLs require the external email provider integration.
* TOTP setup and login are implemented locally with encrypted secrets and recovery codes. Email verification is off by default and remains provider-dependent.

## Known limitations
* No MFA; no password reset flow; no self-service e-mail verification.
* Uploads use local disk by default; set `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` to use a private Supabase Storage bucket instead (`backend/app/storage.py`). Switching does not move existing files.
* The Supabase integration has been verified on plain PostgreSQL and against a mocked Storage API only, not against a live Supabase project (see `docs/SUPABASE.md`).
* Oversized uploads return HTTP 400 (not 413), matching the previous API.
* Reports are capped to what fits in memory/one response (no streaming); PDF export is a simple tabular layout.
* One currency per business; amounts are JS numbers (2 dp).
* Single-process maintenance job (hourly overdue/reminder refresh); statuses are also refreshed on reads. A multi-instance deployment should run the job once (e.g. a cron hitting a dedicated endpoint) — the operations are idempotent, so duplicates are harmless.
* Frontend has no unit tests; UI coverage is the Playwright journey.
* Web fonts load from Google Fonts; the UI falls back to system fonts if blocked.
