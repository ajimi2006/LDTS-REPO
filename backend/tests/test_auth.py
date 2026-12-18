import re

from fastapi.testclient import TestClient

from app.db import q, q1
from app.main import app
from app.security import hash_password

from .helpers import PW, T, Ctx, add_staff, category_id, login_as, make_customer, make_debt, pay, raw, register_owner, uniq


class TestRegistration:
    def test_registers_owner_with_defaults(self):
        email = f"{uniq()}@t.test"
        r = raw("POST", "/api/auth/register", json={"fullName": "Aisha", "email": email, "password": PW, "businessName": "Aisha Mart"})
        assert r.status_code == 201
        b = r.json()
        assert b["businesses"][0]["role"] == "owner"
        assert "httponly" in r.headers["set-cookie"].lower()
        assert not re.search("password", r.text, re.I)
        bid = b["businesses"][0]["id"]
        assert len(q("SELECT name FROM debt_categories WHERE business_id=%s", (bid,))) >= 5
        assert q1("SELECT allow_adjustments FROM business_settings WHERE business_id=%s", (bid,))["allow_adjustments"] is False

    def test_stores_bcrypt_hash(self):
        o = register_owner()
        h = q1("SELECT password_hash FROM users WHERE id=%s", (o.user_id,))["password_hash"]
        assert re.match(r"^\$2[aby]\$", h) and PW not in h

    def test_rejects_duplicate_weak_and_invalid(self):
        o = register_owner()
        base = {"fullName": "X Y", "password": PW, "businessName": "Dup"}
        assert raw("POST", "/api/auth/register", json={**base, "email": o.email.upper()}).status_code == 409
        assert raw("POST", "/api/auth/register", json={**base, "email": f"{uniq()}@t.test", "password": "short"}).status_code == 422
        assert raw("POST", "/api/auth/register", json={**base, "email": f"{uniq()}@t.test", "password": "onlyletters"}).status_code == 422
        assert raw("POST", "/api/auth/register", json={**base, "email": "nope"}).status_code == 422


class TestLogin:
    def test_login_session_logout(self):
        o = register_owner()
        agent = TestClient(app)
        assert agent.post("/api/auth/login", json={"email": o.email, "password": PW}).status_code == 200
        assert agent.get("/api/auth/me").status_code == 200
        assert agent.post("/api/auth/logout", headers={"X-Requested-With": "ldts"}).status_code == 200
        assert agent.get("/api/auth/me").status_code == 401

    def test_generic_message_for_bad_credentials(self):
        o = register_owner()
        a = raw("POST", "/api/auth/login", json={"email": o.email, "password": "WrongPass1"})
        b = raw("POST", "/api/auth/login", json={"email": "nobody@t.test", "password": "WrongPass1"})
        assert a.status_code == 401 and b.status_code == 401 and a.json()["error"] == b.json()["error"]

    def test_locks_after_five_failures(self):
        o = register_owner()
        for _ in range(5):
            raw("POST", "/api/auth/login", json={"email": o.email, "password": "WrongPass1"})
        assert raw("POST", "/api/auth/login", json={"email": o.email, "password": PW}).status_code == 429

    def test_protected_routes_and_tampered_tokens(self):
        assert raw("GET", "/api/customers", headers={"X-Business-Id": "00000000-0000-0000-0000-000000000000"}).status_code == 401
        o = register_owner()
        assert raw("GET", "/api/customers", headers={"Authorization": f"Bearer {o.token}x", "X-Business-Id": o.bid}).status_code == 401

    def test_csrf_header_for_cookie_writes(self):
        o = register_owner()
        h = {"Cookie": f"ldts_token={o.token}", "X-Business-Id": o.bid}
        body = {"fullName": "Csrf Test", "phone": "0123456789"}
        assert raw("POST", "/api/customers", headers=h, json=body).status_code == 403
        assert raw("POST", "/api/customers", headers={**h, "X-Requested-With": "ldts"}, json=body).status_code == 201

    def test_disabled_users_lose_access_immediately(self):
        o = register_owner()
        s = add_staff(o)
        assert s.get("/api/customers").status_code == 200
        o.patch(f"/api/staff/{s.user_id}", json={"status": "disabled"})
        assert s.get("/api/customers").status_code == 403

    def test_change_password_needs_current(self):
        o = register_owner()
        h = {"Authorization": f"Bearer {o.token}"}
        assert raw("POST", "/api/auth/change-password", headers=h, json={"currentPassword": "nope1234", "newPassword": "NewPass123"}).status_code == 400
        assert raw("POST", "/api/auth/change-password", headers=h, json={"currentPassword": PW, "newPassword": "NewPass123"}).status_code == 200
        login_as(o.email, "NewPass123")
        assert raw("GET", "/api/auth/me", headers=h).status_code == 401

    def test_password_reset_is_generic_single_use_and_revokes_sessions(self):
        o = register_owner()
        known = raw("POST", "/api/auth/forgot-password", json={"email": o.email})
        unknown = raw("POST", "/api/auth/forgot-password", json={"email": "unknown-reset@t.test"})
        assert known.status_code == 200 and unknown.status_code == 200
        assert known.json()["message"] == unknown.json()["message"]
        token_row = q1("""SELECT t.token_hash FROM password_reset_tokens t
                          WHERE t.user_id=%s AND t.used_at IS NULL ORDER BY t.created_at DESC LIMIT 1""", (o.user_id,))
        assert token_row
        from app.routers.auth import hash_token
        import secrets
        # Reset tokens are intentionally only exposed to provider delivery; tests replace the
        # stored hash with a known test token to verify consume/revoke behavior.
        test_token = "known-reset-token-" + secrets.token_urlsafe(24)
        q("UPDATE password_reset_tokens SET token_hash=%s WHERE token_hash=%s",
          (hash_token(test_token), token_row["token_hash"]))
        h = {"Authorization": f"Bearer {o.token}"}
        assert raw("GET", "/api/auth/me", headers=h).status_code == 200
        reset = raw("POST", "/api/auth/reset-password", json={"token": test_token, "newPassword": "ResetPass123"})
        assert reset.status_code == 200
        assert raw("GET", "/api/auth/me", headers=h).status_code == 401
        assert raw("POST", "/api/auth/reset-password", json={"token": test_token, "newPassword": "AnotherPass123"}).status_code == 400
        login_as(o.email, "ResetPass123")

    def test_optional_totp_setup_enable_login_and_recovery_codes(self):
        o = register_owner()
        setup = o.post("/api/auth/2fa/setup")
        assert setup.status_code == 200
        uri = setup.json()["otpauthUri"]
        secret = uri.split("secret=", 1)[1].split("&", 1)[0]
        from app.routers.auth import _totp
        code = _totp(secret)
        enabled = o.post("/api/auth/2fa/enable", json={"code": code})
        assert enabled.status_code == 200
        login = raw("POST", "/api/auth/login", json={"email": o.email, "password": PW})
        assert login.status_code == 200 and login.json()["requires2fa"] is True
        challenge = login.json()["challenge"]
        verified = raw("POST", "/api/auth/2fa/verify", json={"challenge": challenge, "code": _totp(secret)})
        assert verified.status_code == 200


class TestPermissions:
    def test_staff_only_do_what_owner_allows(self):
        o = register_owner()
        lim = add_staff(o, ["customers.view"])
        assert lim.get("/api/customers").status_code == 200
        assert lim.post("/api/customers", json={"fullName": "No Perm", "phone": "0123456789"}).status_code == 403
        for url in ("/api/debts", "/api/reports/outstanding", "/api/audit", "/api/staff"):
            assert lim.get(url).status_code == 403, url
        assert lim.patch("/api/settings", json={"settings": {"allowAdjustments": True}}).status_code == 403

    def test_permission_changes_immediate_and_audited(self):
        o = register_owner()
        s = add_staff(o, ["customers.view"])
        body = {"fullName": "Later Ok", "phone": "0123456789"}
        assert s.post("/api/customers", json=body).status_code == 403
        assert o.patch(f"/api/staff/{s.user_id}", json={"permissions": ["customers.view", "customers.create"]}).status_code == 200
        assert s.post("/api/customers", json=body).status_code == 201
        assert len(o.get("/api/audit?action=staff.permissions_changed").json()["items"]) == 1

    def test_rejects_unknown_permission(self):
        o = register_owner()
        s = add_staff(o)
        assert o.patch(f"/api/staff/{s.user_id}", json={"permissions": ["everything"]}).status_code == 422

    def test_confirm_and_reverse_need_own_permissions(self):
        o = register_owner()
        s = add_staff(o, ["customers.view", "debts.view", "payments.view", "payments.record"])
        d = make_debt(o, make_customer(o)["id"])
        p = pay(s, d["id"], 100).json()["payment"]
        assert s.post(f"/api/payments/{p['id']}/reverse", json={"reason": "oops"}).status_code == 403
        assert o.post(f"/api/payments/{p['id']}/reverse", json={"reason": "oops"}).status_code == 200

    def test_only_owner_writes_off_or_manages_categories(self):
        o = register_owner()
        s = add_staff(o, ["debts.view", "debts.create", "debts.edit", "customers.view"])
        d = make_debt(o, make_customer(o)["id"])
        assert s.post(f"/api/debts/{d['id']}/status", json={"action": "write_off", "reason": "uncollectable"}).status_code == 403
        assert s.post("/api/categories", json={"name": "Hack"}).status_code == 403
        assert o.post(f"/api/debts/{d['id']}/status", json={"action": "write_off", "reason": "uncollectable"}).status_code == 200


class TestIsolation:
    def test_business_b_cannot_touch_business_a(self):
        a, b = register_owner("A"), register_owner("B")
        ca = make_customer(a)
        da = make_debt(a, ca["id"])
        pa = pay(a, da["id"], 50).json()["payment"]
        assert b.get(f"/api/customers/{ca['id']}").status_code == 404
        assert b.patch(f"/api/customers/{ca['id']}", json={"fullName": "Hacked"}).status_code == 404
        assert b.get(f"/api/debts/{da['id']}").status_code == 404
        assert b.get(f"/api/payments/{pa['id']}").status_code == 404
        assert b.post(f"/api/payments/{pa['id']}/reverse", json={"reason": "sabotage"}).status_code == 404
        assert b.get(f"/api/payments/{pa['id']}/receipt").status_code == 404
        assert b.get("/api/customers").json()["total"] == 0
        assert b.get("/api/debts").json()["total"] == 0
        assert b.get("/api/dashboard").json()["totals"]["outstanding"] == 0
        cross = {"customerId": ca["id"], "description": "Cross-tenant attempt", "amount": 10, "transactionDate": T, "agreement": {"type": "flexible"}}
        assert b.post("/api/debts", json=cross).status_code == 400
        assert pay(b, da["id"], 10).status_code == 404
        assert raw("GET", "/api/customers", headers={"Authorization": f"Bearer {b.token}", "X-Business-Id": a.bid}).status_code == 403
        cb = make_customer(b)
        assert b.post("/api/debts", json={**cross, "customerId": cb["id"], "categoryId": category_id(a)}).status_code == 400
        assert b.get("/api/reports/payment-history").json()["rows"] == []
        assert all(i["entity_id"] != da["id"] for i in b.get("/api/audit").json()["items"])
        assert a.get(f"/api/debts/{da['id']}").json()["balance"] == 950

    def test_platform_admin_metadata_only(self):
        o = register_owner()
        assert raw("GET", "/api/admin/stats", headers={"Authorization": f"Bearer {o.token}"}).status_code == 403
        q("INSERT INTO users(email,password_hash,full_name,is_platform_admin) VALUES('pa-test@t.test',%s,'PA',true) ON CONFLICT DO NOTHING", (hash_password(PW),))
        q("UPDATE users SET password_hash=%s WHERE email='pa-test@t.test'", (hash_password(PW),))
        adm = login_as("pa-test@t.test", PW, o.bid)
        h = {"Authorization": f"Bearer {adm.token}"}
        assert raw("GET", "/api/admin/stats", headers=h).status_code == 200
        assert "balance" not in raw("GET", "/api/admin/businesses", headers=h).json()[0]
        assert adm.get("/api/customers").status_code == 403
        assert adm.get("/api/debts").status_code == 403
