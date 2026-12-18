"""Supabase-specific behaviour that can be verified without a live Supabase project:
the Storage REST adapter (mocked HTTP) and the RLS lockdown migration (applied to plain Postgres)."""
import httpx

from app import config, storage
from app.db import q, q1

from .helpers import PNG, T, make_customer, make_debt, register_owner


def _mock():
    store, calls = {}, []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, str(req.url), req.headers.get("authorization")))
        key = req.url.path.split("/storage/v1/object/", 1)[1]
        if req.method == "POST":
            store[key] = req.content
            return httpx.Response(200, json={"Key": key})
        if req.method == "GET":
            return httpx.Response(200, content=store[key]) if key in store else httpx.Response(404)
        if req.method == "DELETE":
            store.pop(key, None)
            return httpx.Response(200, json={})
        return httpx.Response(405)
    return httpx.MockTransport(handler), store, calls


def test_uploads_go_to_private_supabase_bucket(monkeypatch):
    transport, store, calls = _mock()
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "service-key")
    monkeypatch.setattr(config, "USE_SUPABASE_STORAGE", True)
    monkeypatch.setattr(storage, "_transport", transport)
    own, other = register_owner(), register_owner()
    c = make_customer(own)
    d = make_debt(own, c["id"], amount=100)
    r = own.form("POST", "/api/payments", data={"debtId": d["id"], "amount": "10", "paymentDate": T, "method": "cash"}, files={"proof": ("s.png", PNG, "image/png")})
    assert r.status_code == 201, r.text
    pid = r.json()["payment"]["id"]
    row = q1("SELECT file_path FROM payment_attachments WHERE payment_id=%s", (pid,))
    assert row["file_path"].startswith("sb://" + own.bid + "/payments/")          # stored in the business's folder
    assert len(store) == 1 and calls[0][0] == "POST" and "/object/ldts-private/" in calls[0][1]
    assert calls[0][2] == "Bearer service-key"                                   # service key is used server-side only
    fid = own.get(f"/api/payments/{pid}").json()["files"][0]["id"]
    got = own.get(f"/api/payments/{pid}/files/{fid}")
    assert got.status_code == 200 and got.content == PNG                          # served through the authorised API route
    assert other.get(f"/api/payments/{pid}/files/{fid}").status_code == 404       # other tenants cannot reach it
    assert "service-key" not in got.text and "supabase" not in str(got.headers).lower()


def test_storage_outage_is_a_clean_error(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "k")
    monkeypatch.setattr(config, "USE_SUPABASE_STORAGE", True)
    monkeypatch.setattr(storage, "_transport", httpx.MockTransport(lambda r: httpx.Response(500)))
    own = register_owner()
    c = make_customer(own)
    r = own.form("PUT", f"/api/customers/{c['id']}/photo", data={"consent": "true"}, files={"photo": ("p.png", PNG, "image/png")})
    assert r.status_code == 502 and r.json()["code"] == "storage"


def test_rls_enabled_on_every_public_table():
    rows = q("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' AND NOT c.relrowsecurity")
    assert rows == [], f"tables without RLS: {rows}"
    assert q1("SELECT count(*)::int n FROM pg_policies WHERE schemaname='public'")["n"] == 0  # deny-by-default: only the backend role is used


def test_migrations_are_recorded_and_idempotent():
    from app.migrate import migrate
    before = q1("SELECT count(*)::int n FROM schema_migrations")["n"]
    migrate(False, config.DATABASE_URL)  # second run applies nothing
    assert q1("SELECT count(*)::int n FROM schema_migrations")["n"] == before >= 4
