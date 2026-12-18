import itertools
import time
from dataclasses import dataclass

from fastapi.testclient import TestClient

from app.db import q, q1
from app.debt_service import today
from app.main import app
from app.schedule import add_days, add_months  # noqa: F401

PW = "Passw0rdTest"
T = today()
_n = itertools.count()
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0000003010100c9fe92ef0000000049454e44ae426082")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def uniq(p="u"):
    return f"{p}{int(time.time() * 1000):x}{next(_n):x}"


def raw(method: str, url: str, **kw):
    """One request without a cookie jar (tests choose auth explicitly: Bearer token or explicit Cookie header)."""
    return TestClient(app).request(method, url, **kw)  # fresh client per call: thread-safe, no shared cookie jar


@dataclass
class Ctx:
    token: str
    bid: str
    user_id: str
    email: str

    def h(self, extra=None):
        return {"Authorization": f"Bearer {self.token}", "X-Business-Id": self.bid, **(extra or {})}

    def get(self, url, **kw): return raw("GET", url, headers=self.h(), **kw)
    def post(self, url, json=None, **kw): return raw("POST", url, headers=self.h(), json=json, **kw)
    def patch(self, url, json=None, **kw): return raw("PATCH", url, headers=self.h(), json=json, **kw)
    def put(self, url, json=None, **kw): return raw("PUT", url, headers=self.h(), json=json, **kw)
    def delete(self, url, **kw): return raw("DELETE", url, headers=self.h(), **kw)
    def form(self, method, url, data=None, files=None): return raw(method, url, headers=self.h(), data=data or {}, files=files)


def token_from(res) -> str:
    return res.cookies.get("ldts_token") or next(c.split("ldts_token=")[1].split(";")[0] for c in res.headers.get_list("set-cookie") if "ldts_token=" in c)


def register_owner(name="Biz") -> Ctx:
    email = f"{uniq('owner')}@t.test"
    r = raw("POST", "/api/auth/register", json={"fullName": "Owner Test", "email": email, "password": PW, "businessName": f"{name} {uniq()}"})
    assert r.status_code == 201, r.text
    b = r.json()
    return Ctx(token_from(r), b["businesses"][0]["id"], b["user"]["id"], email)


def login_as(email, password=PW, bid=None) -> Ctx:
    r = raw("POST", "/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    b = r.json()
    return Ctx(token_from(r), bid or (b["businesses"][0]["id"] if b["businesses"] else b["customerAccounts"][0]["business_id"]), b["user"]["id"], email)


def add_staff(owner: Ctx, permissions=None) -> Ctx:
    email = f"{uniq('staff')}@t.test"
    body = {"fullName": "Staff Test", "email": email, "password": PW}
    if permissions is not None:
        body["permissions"] = permissions
    r = owner.post("/api/staff", json=body)
    assert r.status_code == 201, r.text
    return login_as(email)


def make_customer(c: Ctx, **extra) -> dict:
    r = c.post("/api/customers", json={"fullName": f"Cust {uniq()}", "phone": "0123456789", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def category_id(c: Ctx, name="Credit sale") -> str:
    return next(x["id"] for x in c.get("/api/categories").json() if x["name"] == name)


def make_debt(c: Ctx, customer_id, **o) -> dict:
    body = {"customerId": customer_id, "description": "Test debt", "amount": 1000, "transactionDate": add_days(T, -1), "agreement": {"type": "flexible"}, **o}
    r = c.post("/api/debts", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def pay(c: Ctx, debt_id, amount, **extra):
    return c.post("/api/payments", json={"debtId": debt_id, "amount": amount, "paymentDate": T, "method": "cash", "allowDuplicate": True, **extra})


def debt_of(c: Ctx, id) -> dict:
    return c.get(f"/api/debts/{id}").json()
