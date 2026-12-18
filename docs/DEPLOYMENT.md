# Deployment

The Python API serves the built React app, so one service + Supabase is enough. Set up Supabase first: [SUPABASE.md](SUPABASE.md).

## Docker (any host)
```bash
docker build -t ldts .
docker run -p 4000:4000 \
  -e DATABASE_URL='postgresql://postgres.<ref>:<pw>@aws-0-<region>.pooler.supabase.com:6543/postgres' \
  -e MIGRATION_DATABASE_URL='postgresql://postgres.<ref>:<pw>@aws-0-<region>.pooler.supabase.com:5432/postgres' \
  -e SUPABASE_URL=https://<ref>.supabase.co -e SUPABASE_SERVICE_ROLE_KEY=... \
  -e JWT_SECRET=$(openssl rand -hex 48) -e APP_URL=https://your-domain \
  ldts
```
Migrations run automatically on start. Health check: `GET /api/health`. Put it behind HTTPS (the cookie is `Secure` in production). The image has **not been build-tested** in the development environment (no Docker daemon), so run the build once before relying on it.

Without `SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY` uploads go to local disk: mount a persistent volume at `/data` (`UPLOAD_DIR=/data/uploads`).

## Render
`render.yaml` defines a Docker web service. Fill the `sync: false` variables in the Render dashboard (they are never stored in the repo). Set `APP_URL` after the first deploy.

## Separate hosting for web and API
Build the web app with `VITE_API_URL=https://api.example.com`, host `web/dist` statically (with SPA fallback to `index.html`), and set the API's `CORS_ORIGINS` to the web origin. Cross-site cookies require HTTPS on both.

## Operations
* Backups: Supabase provides daily backups on paid plans (enable Point-in-Time Recovery for finance data).
* Scaling: the API is stateless (JWT sessions). The rate limiter is in-memory per instance; use a shared store if you run several instances.
* Secrets: `DATABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET` only as host environment variables.
