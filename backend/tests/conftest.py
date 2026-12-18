import os

os.environ["APP_ENV"] = "test"  # must be set before the app is imported

import psycopg
import pytest

from app import config


@pytest.fixture(scope="session", autouse=True)
def _database():
    """Recreate the schema from scratch so tests always run against the real migrations."""
    if "test" not in config.DATABASE_URL.lower():
        raise RuntimeError("Refusing to reset a non-test database")
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    from app.migrate import migrate
    migrate(False, config.DATABASE_URL)
    yield
    from app.db import close_pool
    close_pool()
