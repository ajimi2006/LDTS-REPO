"""Seeds demo data by driving the real API (so every rule, audit entry and notification is exercised).
Safe to re-run: skips if the demo owner already exists.   Usage: python -m app.seed"""
import sys

from fastapi.testclient import TestClient

from .db import close_pool, q, q1
from .debt_service import today
from .migrate import migrate
from .schedule import add_days, add_months
from .security import hash_password

DEMO = {"password": "Demo1234", "admin": "admin@ldts.test", "owner": "owner@demo-store.test", "staff": "staff@demo-store.test",
        "customer": "aminah@customer.test", "owner2": "owner@other-shop.test"}


def seed(log: bool = True):
    migrate(False)
    if q1("SELECT 1 FROM users WHERE email=%s", (DEMO["owner"],)):
        if log:
            print("Demo data already present - skipping.")
        return
    from .main import app
    T = today()
    pw = DEMO["password"]
    H = {"X-Requested-With": "ldts"}

    q("INSERT INTO users(email,password_hash,full_name,is_platform_admin) VALUES(%s,%s,'Platform Admin',true) ON CONFLICT DO NOTHING", (DEMO["admin"], hash_password(pw)))

    def client() -> TestClient:
        return TestClient(app, headers=H)

    def must(r, what):
        if r.status_code >= 300:
            raise RuntimeError(f"{what}: {r.status_code} {r.text}")
        return r.json()

    owner = client()
    reg = must(owner.post("/api/auth/register", json={"fullName": "Hasan Rahman", "email": DEMO["owner"], "password": pw, "businessName": "Rahman Laptops & Groceries",
                                                      "businessType": "retail", "phone": "012-3456789"}), "register")
    bid = reg["businesses"][0]["id"]
    owner.headers["X-Business-Id"] = bid

    must(owner.post("/api/staff", json={"fullName": "Siti Nurhaliza", "email": DEMO["staff"], "password": pw,
                                        "permissions": ["customers.view", "customers.create", "customers.edit", "debts.view", "debts.create", "payments.view", "payments.record"]}), "staff")
    staff = client()
    must(staff.post("/api/auth/login", json={"email": DEMO["staff"], "password": pw}), "staff login")
    staff.headers["X-Business-Id"] = bid

    cats = must(owner.get("/api/categories"), "cats")
    cat = lambda n: next(c["id"] for c in cats if c["name"] == n)  # noqa: E731
    mk = lambda name, phone, email=None: must(owner.post("/api/customers", json={"fullName": name, "phone": phone, **({"email": email} if email else {})}), "customer")  # noqa: E731
    aminah = mk("Aminah Binti Yusof", "0191234567", DEMO["customer"])
    kumar = mk("Kumar Selvam", "0127654321", "kumar@customer.test")
    lee = mk("Lee Mei Ling", "0165550101")
    farid = mk("Farid Ismail", "0113332211")
    mk("Nurul Huda", "0138889900")

    # A: laptop RM1,000 in 5 monthly instalments of RM200, started 2 months ago -> partially paid, with an overdue instalment
    lap = must(owner.post("/api/debts", json={"customerId": aminah["id"], "categoryId": cat("Instalment transaction"), "description": "Acer Aspire 5 laptop", "amount": 1000,
                                              "transactionDate": add_months(T, -2), "agreement": {"type": "instalment", "frequency": "monthly", "instalmentCount": 5,
                                                                                                  "firstDueDate": add_months(T, -1), "details": "RM200 per month"}}), "laptop")
    must(staff.post("/api/payments", json={"debtId": lap["id"], "amount": 200, "paymentDate": add_months(T, -1), "method": "cash", "notes": "First instalment"}), "pay")
    must(owner.post("/api/payments", json={"debtId": lap["id"], "amount": 300, "paymentDate": add_days(T, -3), "method": "bank_transfer", "notes": "Extra payment"}), "pay")
    # B: grocery credit, partial
    groc = must(owner.post("/api/debts", json={"customerId": kumar["id"], "categoryId": cat("Credit sale"), "description": "Monthly groceries on credit", "amount": 180.5,
                                               "transactionDate": add_days(T, -10), "dueDate": add_days(T, 5), "agreement": {"type": "one_time", "firstDueDate": add_days(T, 5)}}), "groc")
    must(staff.post("/api/payments", json={"debtId": groc["id"], "amount": 80.5, "paymentDate": add_days(T, -2), "method": "e_wallet"}), "pay")
    # C: service debt, settled
    svc = must(owner.post("/api/debts", json={"customerId": lee["id"], "categoryId": cat("Service debt"), "description": "Air-cond servicing", "amount": 350,
                                              "transactionDate": add_days(T, -20), "dueDate": add_days(T, -5), "agreement": {"type": "one_time", "firstDueDate": add_days(T, -5)}}), "svc")
    must(owner.post("/api/payments", json={"debtId": svc["id"], "amount": 350, "paymentDate": add_days(T, -6), "method": "cash"}), "pay")
    # D: personal loan with flexible repayment
    loan = must(owner.post("/api/debts", json={"customerId": farid["id"], "categoryId": cat("Personal loan"), "description": "Personal loan", "amount": 2000, "transactionDate": add_days(T, -45),
                                               "agreement": {"type": "flexible", "finalDueDate": add_days(T, 120), "details": "Pay what you can; settle within 4 months"}}), "loan")
    must(owner.post("/api/payments", json={"debtId": loan["id"], "amount": 400, "paymentDate": add_days(T, -15), "method": "bank_transfer"}), "pay")
    # E: overdue
    must(owner.post("/api/debts", json={"customerId": farid["id"], "categoryId": cat("Credit sale"), "description": "Phone accessories", "amount": 260, "transactionDate": add_days(T, -40),
                                        "dueDate": add_days(T, -12), "agreement": {"type": "one_time", "firstDueDate": add_days(T, -12)}}), "overdue")
    # a payment entered against the wrong customer, then reversed by the owner (shows the audit trail)
    wrong = owner.post("/api/payments", json={"debtId": groc["id"], "amount": 50, "paymentDate": add_days(T, -1), "method": "cash", "allowDuplicate": True})
    if wrong.status_code == 201:
        owner.post(f"/api/payments/{wrong.json()['payment']['id']}/reverse", json={"reason": "Entered against wrong customer"})
    # portal invitation + a customer-submitted (pending) payment
    inv = must(owner.post(f"/api/customers/{aminah['id']}/invite", json={}), "invite")
    token = inv["inviteUrl"].split("/")[-1]
    must(client().post(f"/api/auth/invitations/{token}/accept", json={"password": pw}), "accept")
    cust = client()
    must(cust.post("/api/auth/login", json={"email": DEMO["customer"], "password": pw}), "customer login")
    cust.headers["X-Business-Id"] = bid
    must(cust.post("/api/portal/payments", data={"debtId": lap["id"], "amount": "100", "paymentDate": add_days(T, -1), "method": "bank_transfer", "notes": "Transferred via online banking"}), "portal pay")

    # a second, independent business (for data-isolation demos)
    o2 = client()
    r2 = must(o2.post("/api/auth/register", json={"fullName": "Tan Wei Ming", "email": DEMO["owner2"], "password": pw, "businessName": "Tan Services", "businessType": "services"}), "register2")
    o2.headers["X-Business-Id"] = r2["businesses"][0]["id"]
    c2 = must(o2.post("/api/customers", json={"fullName": "Chong Ah Kow", "phone": "0123000111"}), "c2")
    cats2 = must(o2.get("/api/categories"), "cats2")
    must(o2.post("/api/debts", json={"customerId": c2["id"], "categoryId": cats2[0]["id"], "description": "Website maintenance", "amount": 900, "transactionDate": add_days(T, -7),
                                     "dueDate": add_days(T, 14), "agreement": {"type": "one_time", "firstDueDate": add_days(T, 14)}}), "d2")
    if log:
        print("Seeded demo data. Password for all demo accounts:", pw)


if __name__ == "__main__":
    try:
        seed()
    except Exception as e:  # noqa: BLE001
        print("seed failed:", e, file=sys.stderr)
        sys.exit(1)
    finally:
        close_pool()
