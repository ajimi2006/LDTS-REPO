# API reference

Base path `/api`. JSON in/out. Authentication: httpOnly cookie `ldts_token` (browser) or `Authorization: Bearer <jwt>`.
Cookie-authenticated **writes** must send `X-Requested-With: ldts` (CSRF defence). Staff routes also need `X-Business-Id: <uuid>`; the caller's membership and permissions are re-read from the database on every request.
Errors: `{ "error": "message", "code": "validation|forbidden|not_found|conflict|…", "details": [...] }` (422 validation, 401, 403, 404, 409, 429).
Money is a JSON number with ≤2 decimals; dates are `YYYY-MM-DD`.

Permissions: `customers.view|create|edit`, `debts.view|create|edit`, `payments.view|record|confirm|reverse`, `reports.view`, `audit.view`. **Owner** has all plus owner-only actions (staff, settings, categories, adjustments, write-off, employee-activity report).

## Auth — public
| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | `{fullName,email,password,businessName,businessType?,phone?,currency?}` creates user + business + owner membership + default categories/settings |
| POST | `/auth/login` | `{email,password}` → session cookie; 5 failures lock the account 15 min |
| POST | `/auth/logout` | clears cookie |
| POST | `/auth/forgot-password` | `{email}`; generic response; creates a 30-minute hashed reset token and is rate-limited |
| POST | `/auth/reset-password` | `{token,newPassword}`; consumes the token once and revokes existing JWT sessions |
| POST | `/auth/logout-everywhere` | increments the authenticated user's token version and revokes existing JWT sessions |
| POST | `/auth/2fa/setup` | owner-only; returns an authenticator setup URI and 10 recovery codes |
| POST | `/auth/2fa/enable` | `{code}`; verifies a TOTP code and enables encrypted TOTP secrets |
| POST | `/auth/2fa/verify` | `{challenge,code}`; completes login using TOTP or a one-time recovery code |
| GET | `/auth/me` | user + business memberships + customer accounts |
| POST | `/auth/change-password` | `{currentPassword,newPassword}` |
| GET | `/auth/invitations/:token` | invitation details (customer name, business) |
| POST | `/auth/invitations/:token/accept` | `{password}` — creates (or links, with the existing password) the portal account |

## Customers — staff
| | | |
|---|---|---|
| GET | `/customers?search&status&hasBalance&sort=name\|outstanding\|created&dir&page&pageSize` | list with outstanding/repaid totals |
| POST | `/customers` | `{fullName,phone,email?,address?,notes?}` |
| GET / PATCH | `/customers/:id` | profile with debts and payments / edit (incl. `status`) |
| PUT / DELETE / GET | `/customers/:id/photo` | multipart `photo` + `consent=true` / remove / fetch (private) |
| POST | `/customers/:id/invite` | `{email?}` → `{inviteUrl}` (single use, 7 days; stored hashed) |

## Debts — staff
| | | |
|---|---|---|
| GET | `/debts?search&status(active\|overdue\|…)&customerId&categoryId&from&to&sort&dir&page` | |
| POST | `/debts` | `{customerId,categoryId?,description,amount,transactionDate,dueDate?,notes?,startAsPending?,agreement}` |
| GET | `/debts/:id` | balance, agreement + history, schedule with per-instalment paid/remaining, payments, adjustments, attachments |
| PATCH | `/debts/:id` | description, notes, category, dates (not amount) |
| PUT | `/debts/:id/agreement` | `{agreement, reason}` new version for the remaining balance |
| POST | `/debts/:id/status` | `{action: activate\|cancel\|write_off, reason}` |
| POST | `/debts/:id/adjustments` | owner only, requires `allow_adjustments` setting; signed amount |
| POST / GET | `/debts/:id/attachments[/:aid]` | multipart `files` / download |
| GET/POST/PATCH | `/categories` | list / create / rename-or-deactivate (owner) |

`agreement`: `{type: one_time|instalment|flexible, firstDueDate?, frequency?: weekly|biweekly|monthly|custom, instalmentCount?, expectedAmount?, finalDueDate?, details?, customSchedule?: [{dueDate,amount}]}`

## Payments — staff
| | | |
|---|---|---|
| GET | `/payments?status&method&customerId&debtId&from&to&search&page` | |
| POST | `/payments` | JSON or multipart (`proof` files): `{debtId,amount,paymentDate,method,notes?,idempotencyKey?,allowDuplicate?}`. Confirmed immediately unless the business requires confirmation and the caller lacks `payments.confirm` |
| GET | `/payments/:id` · `/payments/:id/files/:fid` · `/payments/:id/receipt` | detail / proof / PDF receipt (confirmed only) |
| POST | `/payments/:id/confirm \| reject \| reverse` | `{reason}` (required for reject/reverse) |

## Dashboard, reports, notifications — staff
* `GET /dashboard?from&to` totals, trend, status breakdown, upcoming, recent activity.
* `GET /reports/:type?from&to&search&customerId&categoryId&format=json|csv|pdf` — `outstanding, overdue, customer-debt, payment-history, collections, completed, categories, employee-activity` (owner).
* `GET /notifications?unread=true` · `POST /notifications/:id/read` · `POST /notifications/read-all`.

## Owner administration
`GET/POST /staff` · `PATCH /staff/:userId` (`permissions`, `status`) · `GET/PATCH /settings` · `GET /audit?entityType&action&userId&page`.

## Customer portal (`/portal`, requires a linked customer account; `X-Business-Id` selects the business if several)
`GET /summary` · `/debts` · `/debts/:id` · `/payments` · `/payments/:id/receipt` · `POST /payments` (always *pending*) · `/notifications` (+ `/read`, `/read-all`) · `GET/PATCH /profile`.

## Platform admin (`/admin`, `is_platform_admin`)
`GET /stats` · `GET /businesses` (counts only) · `PATCH /businesses/:id` `{status}` · `GET /users` · `PATCH /users/:id` `{status}`. No endpoint exposes customers, debts or payments.
