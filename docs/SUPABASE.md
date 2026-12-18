# Supabase setup

LDTS uses **Supabase as its hosted PostgreSQL database** (and, optionally, as private file storage). The Python backend connects straight to Postgres and keeps its own login (bcrypt + JWT), so Supabase Auth is **not** used. Every permission rule is enforced in the backend, and the database itself is locked against direct access (below).

## 1. Create the project
1. supabase.com → New project. Save the **database password**.
2. Project Settings → Database → *Connection string*. You need two strings:
   * **Transaction pooler** (port **6543**) → `DATABASE_URL` (used by the running app).
   * **Session pooler** or direct (port **5432**) → `MIGRATION_DATABASE_URL` (used to apply schema changes).

## 2. Configure
```bash
cp backend/.env.example backend/.env        # then fill in DATABASE_URL, MIGRATION_DATABASE_URL, JWT_SECRET
npm run install:all
npm run migrate                             # applies supabase/migrations/*.sql in order
npm run seed                                # optional demo data (not for production)
npm run dev:server  &  npm run dev:web
```
Migrations also run automatically whenever the server starts. They are recorded in the `schema_migrations` table and are safe to re-run. The same files work with the Supabase CLI (`supabase db push`) because they live in `supabase/migrations/`.

## 3. File storage (optional, recommended in production)
Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (Project Settings → API → `service_role`). Uploads (payment proofs, customer photos, debt documents) then go to the **private** bucket `ldts-private` (created by migration 004 if it does not exist; otherwise create it as *Private* in Storage). Files are never public: every download goes through an authorised API route that checks the caller's business. Without these two variables the app stores files on local disk (`UPLOAD_DIR`), which needs a persistent volume in production.

> Existing local-disk files are not migrated automatically. Files stored in Supabase are recorded as `sb://<path>`, local ones as plain paths, and the app reads both.

## 4. Security model on Supabase
* Supabase exposes the `public` schema through its REST API (PostgREST) using the `anon`/`authenticated` roles. Migration **004** enables **Row Level Security on every table with no policies** and revokes those roles' privileges (tables, views, sequences). Result: nobody can read or write data except through this backend, which connects as the `postgres` role.
* **Never put the `service_role` key, the database password or `JWT_SECRET` in the web app or in git.** They live only in backend environment variables (`.env` is git-ignored; on Render/other hosts use their secret store).
* The web app never talks to Supabase directly, so no Supabase key is shipped to browsers.

## 5. First-run checklist (not verifiable without your project)
Everything below was *not* run against a real Supabase project during development; the database layer was tested on PostgreSQL 16 and the storage adapter against a mocked HTTP server. Please check on your project:
- [ ] `npm run migrate` completes (4 migrations) and `select name from schema_migrations` lists them.
- [ ] Supabase dashboard → Authentication → Policies shows **RLS enabled** on all `public` tables.
- [ ] `curl https://<ref>.supabase.co/rest/v1/users -H "apikey: <anon key>"` returns an empty list or a permission error, **not** data.
- [ ] Storage → bucket `ldts-private` exists and is **Private**.
- [ ] Register a business, record a payment with a proof image, open it again (proves upload + download).
- [ ] If you see `prepared statement ... already exists` errors you are on the transaction pooler without the app's settings — the app disables prepared statements for this reason; do not change `prepare_threshold`.
