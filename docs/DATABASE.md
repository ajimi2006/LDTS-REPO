# Database

Supabase (hosted PostgreSQL). Migrations are plain SQL in `supabase/migrations`, applied in filename order and tracked in `schema_migrations` (`npm run migrate`, also run on server start; also compatible with `supabase db push`). Migration 004 turns on Row Level Security for every table (no policies) and revokes the `anon`/`authenticated` roles, so the data is reachable only through the backend — see [SUPABASE.md](SUPABASE.md).

## Entities
| Table | Purpose |
|---|---|
| `users` | Every login (owner, staff, customer, platform admin). Unique case-insensitive email; lockout counters |
| `businesses`, `business_settings` | Tenants and their rules (payment methods, confirmation policy, adjustments on/off, reminder days, reference prefix, channel flags) |
| `memberships` | user ↔ business, role `owner|staff`, `permissions text[]`, status |
| `customers` | Per-business customers; optional `user_id` linking the portal login; consent-flagged photo path |
| `customer_invitations` | Hashed single-use tokens with expiry |
| `debt_categories` | Per-business, owner-defined |
| `debts` | Reference, description, original amount, dates, status, creator |
| `repayment_agreements` | **Versioned** arrangement (`one_time/instalment/flexible`), `is_current`, `change_reason`, `paid_baseline` |
| `scheduled_repayments` | Instalments per agreement version |
| `payments`, `payment_attachments` | Amount, method, status `pending/confirmed/rejected/reversed`, source `staff/customer`, idempotency key, decision reason |
| `adjustments` | Signed, owner-approved |
| `debt_attachments` | Supporting documents |
| `notifications`, `notification_reads` | In-app messages for staff (per-user read state) and customers |
| `audit_logs` | Append-only (trigger blocks UPDATE/DELETE) |
| `password_reset_tokens` | Hashed 30-minute, single-use password reset tokens; used tokens remain for audit history |

Views: `debt_balances` (single source of truth for balance) and `open_instalments` (instalments not yet covered by payments).

## Integrity design
* **Tenant isolation at the schema level:** child tables reference parents with composite keys `(id, business_id)` — e.g. `payments(debt_id, business_id) → debts(id, business_id)` — so a row can never point at another tenant's parent.
* CHECK constraints: positive amounts, valid status/role enumerations. Unique: `(business_id, reference)` for debts and payments; `(business_id, idempotency_key)`; one *current* agreement per debt (partial unique index); one portal account per customer per business.
* Indexes on `(business_id, status)`, `(business_id, due_date)`, `payments(debt_id, status)`, `(business_id, payment_date)`, audit `(business_id, created_at)`.
* Money: `numeric(14,2)`; the API reads it as Python floats (2 dp, < 10^12) and validates inputs to at most 2 decimals.
* Dates: `date` columns; "today" uses the configured `BUSINESS_TIMEZONE`.

## Reset / inspect
```bash
npm run migrate                       # apply pending migrations
psql "$MIGRATION_DATABASE_URL" -c '\dt'
psql "$MIGRATION_DATABASE_URL" -c 'select * from debt_balances limit 5'
```
