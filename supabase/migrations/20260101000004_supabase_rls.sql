-- Supabase hardening.
-- Supabase exposes every table in the `public` schema through its auto-generated REST API (PostgREST) to the
-- `anon` and `authenticated` roles. LDTS never uses that API: all access goes through the FastAPI backend,
-- which connects with a privileged database role. So we (1) enable Row Level Security on every table with
-- NO policies (deny-all for anon/authenticated) and (2) revoke their privileges, including on the views.
-- The backend role (postgres / service role) bypasses RLS, so the application is unaffected.
-- On a plain PostgreSQL server (no anon/authenticated roles) the REVOKE part is skipped automatically.

DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
  ALTER TABLE public.schema_migrations ENABLE ROW LEVEL SECURITY;

  FOREACH t IN ARRAY ARRAY['anon','authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = t) THEN
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', t);
      EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', t);
      EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM %I', t);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', t);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', t);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM %I', t);
    END IF;
  END LOOP;
END $$;

-- Private storage bucket for uploads (payment proofs, supporting documents, customer photos).
-- Only created on Supabase (where the storage schema exists). Not public: files are served by the backend after authorisation.
DO $$
BEGIN
  IF to_regclass('storage.buckets') IS NOT NULL THEN
    EXECUTE $q$INSERT INTO storage.buckets (id, name, public) VALUES ('ldts-private', 'ldts-private', false) ON CONFLICT (id) DO NOTHING$q$;
  END IF;
END $$;
