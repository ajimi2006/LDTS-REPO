"""Applies supabase/migrations/*.sql in order, once each, tracked in schema_migrations. Safe to run repeatedly and from several instances."""
import sys

import psycopg

from . import config


# The Node version tracked these as 001_init.sql etc. An existing database keeps working: they count as already applied.
LEGACY = {"20260101000001_init.sql": "001_init.sql", "20260101000002_agreement_baseline.sql": "002_agreement_baseline.sql",
          "20260101000003_open_instalments.sql": "003_open_instalments.sql"}


def migrate(log: bool = True, url: str | None = None):
    with psycopg.connect(url or config.MIGRATION_DATABASE_URL, autocommit=True, prepare_threshold=None) as c:
        c.execute("SELECT pg_advisory_lock(727001)")  # one migrator at a time
        try:
            c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
            for f in sorted(config.MIGRATIONS_DIR.glob("*.sql")):
                if c.execute("SELECT 1 FROM schema_migrations WHERE name IN (%s,%s)", (f.name, LEGACY.get(f.name, f.name))).fetchone():
                    continue
                with c.transaction():
                    c.execute(f.read_text())
                    c.execute("INSERT INTO schema_migrations(name) VALUES(%s)", (f.name,))
                if log:
                    print("applied", f.name)
        finally:
            c.execute("SELECT pg_advisory_unlock(727001)")


if __name__ == "__main__":
    try:
        migrate()
    except Exception as e:  # noqa: BLE001
        print("migration failed:", e, file=sys.stderr)
        sys.exit(1)
