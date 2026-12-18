# Security notes

| Requirement | Implementation |
|---|---|
| Password hashing | bcrypt (cost 12); policy ≥ 8 chars with letter + number; generic login errors; dummy hash comparison on unknown email; 5 failures → 15 min lock |
| Sessions | JWT (8 h) in an **httpOnly, SameSite** cookie (`Secure` + `SameSite=None` in production). User row re-read every request, so disabling an account is immediate |
| Session revocation | JWT payload includes `token_version`; password changes, password resets and logout-everywhere increment the database version |
| Password recovery | Reset tokens are random, stored only as SHA-256 hashes, expire after 30 minutes and are invalidated after use; unknown-email responses are generic |
| TOTP 2FA | TOTP secrets are Fernet-encrypted with a key derived from `JWT_SECRET`; recovery codes are stored as SHA-256 hashes and removed after use |
| CSRF | Cookie-authenticated unsafe requests need `X-Requested-With`; CORS restricted to `CORS_ORIGINS` |
| Authorisation | Membership + permissions read from DB each request; owner-only routes; portal queries all scoped to the caller's customer id |
| Tenant isolation | `business_id` on every tenant table, composite FKs, all queries scoped; verified by tests that attempt cross-tenant reads/writes |
| Validation | pydantic on every input; money ≤ 2 dp; UUID/date formats; unknown fields ignored (a client cannot set balance or status) |
| SQL injection | Parameterised queries only; sort columns are whitelisted |
| Uploads | Type + extension whitelist (JPG/PNG/WebP/PDF), magic-byte check, 5 MB cap, random filenames, stored outside web root, served via authorised routes with `nosniff` |
| Rate limiting | Global 600/min; login 20/15 min; register 20/h; invitations 30/15 min (off in tests) |
| Headers | CSP, HSTS (production), nosniff, frame/referrer/CORP/COOP headers set by middleware; API docs disabled in production |
| Errors | Safe messages; stack traces never sent to clients |
| Audit | Append-only, DB-enforced; records actor, action, entity, details, IP |
| CSV export | Cells starting with `= + - @` are prefixed to prevent spreadsheet formula injection |
| Database access | Supabase RLS enabled on all tables with no policies and `anon`/`authenticated` privileges revoked (migration 004): the auto-exposed REST API cannot read data; only the backend role can. The `service_role` key is server-side only |
| Secrets | Env vars only; production refuses to start without `JWT_SECRET`; `.env` git-ignored |
| Platform admin | Separate role/endpoints exposing tenant metadata only, never customer or financial data |

Before going live: set a strong `JWT_SECRET`, use HTTPS, store uploads in the private Supabase bucket (or an encrypted persistent volume), enable Supabase backups, run the checklist in `docs/SUPABASE.md`, and review `CORS_ORIGINS`.
