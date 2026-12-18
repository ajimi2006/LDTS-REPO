"""PostgreSQL access (works with local Postgres and Supabase). Plain parameterised SQL via psycopg 3."""
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.adapt import Loader
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import config


class _FloatLoader(Loader):  # numeric(14,2) -> float (2 dp money, safe range)
    def load(self, data):
        return float(bytes(data).decode())


class _StrLoader(Loader):  # date -> 'YYYY-MM-DD'
    def load(self, data):
        return bytes(data).decode()


psycopg.adapters.register_loader("numeric", _FloatLoader)
psycopg.adapters.register_loader("date", _StrLoader)

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            config.DATABASE_URL, min_size=1, max_size=int(__import__("os").environ.get("DB_POOL_MAX", "10")), open=False,
            # prepare_threshold=None: compatible with Supabase's transaction pooler (pgbouncer, port 6543).
            kwargs={"row_factory": dict_row, "prepare_threshold": None}, timeout=15,
        )
        _pool.open(wait=True, timeout=15)
    return _pool


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def q(sql: str, params: Any = None, db: psycopg.Connection | None = None) -> list[dict]:
    if db is not None:
        cur = db.execute(sql, params)
        return cur.fetchall() if cur.description else []
    with get_pool().connection() as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else []


def q1(sql: str, params: Any = None, db: psycopg.Connection | None = None) -> dict | None:
    rows = q(sql, params, db)
    return rows[0] if rows else None


@contextmanager
def tx() -> Iterator[psycopg.Connection]:
    """One database transaction: commits on success, rolls back on any exception."""
    with get_pool().connection() as c:
        yield c
