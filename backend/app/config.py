import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # project root (contains backend/, web/, supabase/)


def _load_dotenv():
    """Tiny .env loader (backend/.env) so no extra dependency is needed. Real environment variables win."""
    f = ROOT / "backend" / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

ENV = os.environ.get("APP_ENV", os.environ.get("NODE_ENV", "development"))
IS_TEST = ENV == "test"
IS_PROD = ENV == "production"


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.lower() in ("1", "true", "yes")


_default_db = "postgresql://postgres:postgres@localhost:5432/ldts"
_default_test_db = "postgresql://postgres:postgres@localhost:5432/ldts_test"
DATABASE_URL = (os.environ.get("TEST_DATABASE_URL", _default_test_db) if IS_TEST else os.environ.get("DATABASE_URL", _default_db))
JWT_SECRET = os.environ.get("JWT_SECRET", "test-secret-test-secret-test-secret!" if IS_TEST else "dev-only-insecure-secret-change-me-please-0000")
JWT_EXPIRES_HOURS = int(os.environ.get("JWT_EXPIRES_HOURS", "8"))
CORS_ORIGINS = [s.strip() for s in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if s.strip()]
APP_URL = os.environ.get("APP_URL", "http://localhost:5173")
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", str(ROOT / "backend" / "uploads"))).resolve()
MAX_UPLOAD_BYTES = int(float(os.environ.get("MAX_UPLOAD_MB", "5")) * 1024 * 1024)
RATE_LIMIT_ENABLED = _bool("RATE_LIMIT_ENABLED", not IS_TEST)
WEB_DIST_DIR = Path(os.environ.get("WEB_DIST_DIR", str(ROOT / "web" / "dist"))).resolve()
TIMEZONE = os.environ.get("BUSINESS_TIMEZONE", "Asia/Kuala_Lumpur")
BCRYPT_ROUNDS = int(os.environ.get("BCRYPT_ROUNDS", "4" if IS_TEST else "12"))
MIGRATIONS_DIR = Path(os.environ.get("MIGRATIONS_DIR", str(ROOT / "supabase" / "migrations"))).resolve()

# Supabase Storage (optional). When both are set, uploads go to a private Supabase bucket instead of local disk.
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "ldts-private")
USE_SUPABASE_STORAGE = bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)

if IS_PROD and JWT_SECRET.startswith("dev-only"):
    raise RuntimeError("JWT_SECRET must be set in production")

# Migrations may need a direct/session connection (Supabase: port 5432) while the app uses the transaction pooler (6543).
MIGRATION_DATABASE_URL = os.environ.get("MIGRATION_DATABASE_URL") or DATABASE_URL
