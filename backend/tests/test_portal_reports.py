from app.db import q, q1

from .helpers import PNG, PW, T, Ctx, add_days, add_staff, debt_of, login_as, make_customer, make_debt, pay, raw, register_owner, uniq


def invite(own: Ctx, customer_id, email) -> str:
    inv = own.post(f"/api/customers/{customer_id}/invite", json={"email": email})
    assert inv.status_code == 201, inv.text
    return inv.json()["inviteUrl"].split("/")[-1]


def portal_user(own: Ctx, customer_id) -> Ctx:
    email = f"{uniq('cust')}@t.test"
    token = invite(own, customer_id, email)
    assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": PW}).status_code == 200
    return login_as(email, PW, own.bid)


class Portal:
    def __init__(self, c: Ctx):
        self.c = c

    def get(self, u): return self.c.get(f"/api/portal{u}")
    def post(self, u, json=None): return self.c.post(f"/api/portal{u}", json=json)
    def patch(self, u, json=None): return self.c.patch(f"/api/portal{u}", json=json)


class TestPortal:
    def test_invitation_single_use_expiry_hash_only(self):
        own = register_owner()
        c = make_customer(own)
        email = f"{uniq('inv')}@t.test"
        token = invite(own, c["id"], email)
        assert raw("GET", f"/api/auth/invitations/{token}").json()["email"] == email
        assert raw("GET", "/api/auth/invitations/deadbeef").status_code == 404
        assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": "short"}).status_code == 422
        assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": PW}).status_code == 200
        assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": PW}).status_code == 404
        assert q1("SELECT token_hash FROM customer_invitations WHERE customer_id=%s", (c["id"],))["token_hash"] != token
        expired = invite(own, make_customer(own)["id"], f"{uniq('exp')}@t.test")
        q("UPDATE customer_invitations SET expires_at=now()-interval '1 minute'")
        assert raw("GET", f"/api/auth/invitations/{expired}").status_code == 404

    def test_no_account_takeover_via_invitation(self):
        own, victim = register_owner(), register_owner()
        token = invite(own, make_customer(own)["id"], victim.email)
        assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": "Wrong1234"}).status_code == 401
        assert raw("POST", f"/api/auth/invitations/{token}/accept", json={"password": PW}).status_code == 200

    def test_customers_see_only_their_own_records(self):
        own, other = register_owner(), register_owner()
        c1, c2 = make_customer(own), make_customer(own)
        d1 = make_debt(own, c1["id"], amount=600, description="Laptop")
        d2 = make_debt(own, c2["id"], amount=90, description="Groceries")
        p1 = pay(own, d1["id"], 100).json()["payment"]
        p2 = pay(own, d2["id"], 10).json()["payment"]
        u1 = portal_user(own, c1["id"])
        P = Portal(u1)
        t = P.get("/summary").json()["totals"]
        assert t["outstanding"] == 500 and t["repaid"] == 100 and t["active"] == 1
        debts = P.get("/debts").json()
        assert len(debts) == 1 and debts[0]["id"] == d1["id"]
        detail = P.get(f"/debts/{d1['id']}").json()
        assert detail["balance"] == 500 and len(detail["payments"]) == 1 and "created_by" not in detail
        assert P.get(f"/debts/{d2['id']}").status_code == 404
        assert [p["id"] for p in P.get("/payments").json()] == [p1["id"]]
        assert P.get(f"/payments/{p2['id']}/receipt").status_code == 404
        assert P.get(f"/payments/{p1['id']}/receipt").status_code == 200
        for url in ["/api/customers", "/api/debts", "/api/payments", "/api/reports/outstanding", "/api/audit", "/api/dashboard", "/api/staff", "/api/settings"]:
            assert u1.get(url).status_code == 403, url
        assert u1.post("/api/payments", json={"debtId": d1["id"], "amount": 5, "paymentDate": T, "method": "cash"}).status_code == 403
        assert Portal(other).get(f"/debts/{d1['id']}").status_code == 403

    def test_customer_notifications(self):
        own = register_owner()
        c = make_customer(own)
        u = portal_user(own, c["id"])
        d = make_debt(own, c["id"], amount=200)
        pay(own, d["id"], 50)
        P = Portal(u)
        n = P.get("/notifications").json()
        assert {"debt_created", "payment_confirmed"} <= {x["type"] for x in n}
        assert P.get("/summary").json()["unreadNotifications"] == len(n)
        P.post("/notifications/read-all")
        assert P.get("/summary").json()["unreadNotifications"] == 0

    def test_customer_submitted_payment_flow(self):
        own = register_owner()
        c = make_customer(own)
        u = portal_user(own, c["id"])
        d = make_debt(own, c["id"], amount=300)

        def submit(amount, key=None):
            data = {"debtId": d["id"], "amount": amount, "paymentDate": T, "method": "bank_transfer", "notes": "Via DuitNow", **({"idempotencyKey": key} if key else {})}
            return u.form("POST", "/api/portal/payments", data=data, files={"proof": ("slip.png", PNG, "image/png")})
        key = f"cust-{uniq()}-key"
        s = submit("120", key)
        assert s.status_code == 201, s.text
        assert s.json()["payment"]["status"] == "pending"
        assert submit("120", key).status_code == 200
        full = debt_of(own, d["id"])
        assert full["balance"] == 300 and full["pending_paid"] == 120
        sv = own.get("/api/payments?status=pending").json()
        assert len(sv["items"]) == 1 and sv["items"][0]["source"] == "customer" and sv["items"][0]["attachments"] == 1
        assert any(n["type"] == "payment_recorded" for n in own.get("/api/notifications").json()["items"])
        assert own.post(f"/api/payments/{s.json()['payment']['id']}/confirm", json={}).status_code == 200
        assert debt_of(own, d["id"])["balance"] == 180
        assert Portal(u).get(f"/payments/{s.json()['payment']['id']}/receipt").headers["content-type"] == "application/pdf"
        assert submit("999").status_code == 400
        own.patch("/api/settings", json={"settings": {"allowCustomerPaymentSubmission": False}})
        assert submit("10").status_code == 403

    def test_blocked_and_pending_hidden(self):
        own = register_owner()
        c = make_customer(own)
        u = portal_user(own, c["id"])
        d = make_debt(own, c["id"], startAsPending=True)
        P = Portal(u)
        assert P.get("/debts").json() == []
        assert P.get(f"/debts/{d['id']}").status_code == 404
        own.patch(f"/api/customers/{c['id']}", json={"status": "blocked"})
        assert P.get("/summary").status_code == 403

    def test_profile_limited_and_audited(self):
        own = register_owner()
        c = make_customer(own)
        u = portal_user(own, c["id"])
        assert Portal(u).patch("/profile", json={"phone": "0199998888", "address": "Lot 5", "full_name": "Hacker", "status": "blocked"}).status_code == 200
        prof = own.get(f"/api/customers/{c['id']}").json()
        assert prof["phone"] == "0199998888" and prof["full_name"] != "Hacker" and prof["status"] == "active"


def scenario():
    own = register_owner()
    staff = add_staff(own, ["reports.view", "customers.view"])
    a = make_customer(own, fullName="Alpha Report")
    b = make_customer(own, fullName='=HYPERLINK("http://evil")')
    d1 = make_debt(own, a["id"], amount=1000, description="Alpha laptop")
    make_debt(own, b["id"], amount=200, dueDate=add_days(T, -5), agreement={"type": "one_time", "firstDueDate": add_days(T, -5)})
    d3 = make_debt(own, a["id"], amount=80)
    pay(own, d1["id"], 250)
    pay(own, d3["id"], 80)
    return own, staff, a


class TestReports:
    def test_every_report_consistent(self):
        own, _, _ = scenario()
        get = lambda t, qs="": own.get(f"/api/reports/{t}{qs}").json()  # noqa: E731
        out = get("outstanding")
        assert next(s for s in out["summary"] if s["label"] == "Total outstanding")["value"] == 950 and len(out["rows"]) == 2
        od = get("overdue")
        assert len(od["rows"]) == 1 and od["rows"][0]["days_overdue"] == 5
        cd = get("customer-debt")
        row = next(r for r in cd["rows"] if r["customer"] == "Alpha Report")
        assert row["debts"] == 2 and row["paid"] == 330 and row["balance"] == 750
        ph = get("payment-history")
        assert len(ph["rows"]) == 2 and ph["summary"][1]["value"] == 330
        assert next(s for s in get("collections")["summary"] if s["label"] == "Total collected")["value"] == 330
        comp = get("completed")
        assert len(comp["rows"]) == 1 and comp["rows"][0]["description"] == "Test debt"
        assert sum(r["debts"] for r in get("categories")["rows"]) == 3
        assert get("employee-activity")["rows"][0]["payments_recorded"] == 2
        dash = own.get("/api/dashboard").json()["totals"]
        assert dash["outstanding"] == 950 and dash["collected"] == 330 and dash["completed_debts"] == 1 and dash["active_debts"] == 2 and dash["customers"] == 2

    def test_filters(self):
        own, _, a = scenario()
        assert len(own.get("/api/reports/outstanding?search=laptop").json()["rows"]) == 1
        assert len(own.get(f"/api/reports/outstanding?customerId={a['id']}").json()["rows"]) == 1
        assert own.get(f"/api/reports/payment-history?from={add_days(T, 1)}&to={add_days(T, 9)}").json()["rows"] == []
        assert own.get("/api/reports/outstanding?from=bad").status_code == 422
        assert own.get("/api/reports/nope").status_code == 404

    def test_csv_and_pdf_exports(self):
        own, _, _ = scenario()
        csv = own.get("/api/reports/outstanding?format=csv")
        assert "text/csv" in csv.headers["content-type"]
        assert "Reference,Customer" in csv.text
        assert ",=HYPERLINK" not in csv.text and "'=HYPERLINK" in csv.text
        pdf = own.get("/api/reports/payment-history?format=pdf")
        assert pdf.headers["content-type"] == "application/pdf" and pdf.content[:5] == b"%PDF-"

    def test_permissions(self):
        own, staff, _ = scenario()
        assert staff.get("/api/reports/outstanding").status_code == 200
        assert staff.get("/api/reports/employee-activity").status_code == 403
        assert own.get("/api/reports/employee-activity").status_code == 200

    def test_dashboard_range(self):
        own, _, _ = scenario()
        past = own.get(f"/api/dashboard?from={add_days(T, -60)}&to={add_days(T, -30)}").json()
        assert past["totals"]["collected"] == 0 and past["trend"] == []
        now = own.get(f"/api/dashboard?from={add_days(T, -7)}&to={T}").json()
        assert now["totals"]["collected"] == 330 and len(now["trend"]) > 0 and len(now["recentPayments"]) == 2


class TestSettings:
    def test_owner_configures(self):
        own = register_owner()
        c = make_customer(own)
        assert own.patch("/api/settings", json={"settings": {"paymentMethods": ["cash", "cheque"], "referencePrefix": "ABC"}}).status_code == 200
        d = make_debt(own, c["id"])
        assert d["reference"].startswith("ABC-")
        assert pay(own, d["id"], 10, method="cheque").status_code == 201
        assert pay(own, d["id"], 10, method="e_wallet").status_code == 400
        assert own.patch("/api/settings", json={"settings": {"paymentMethods": ["Bad Method!"]}}).status_code == 422
        assert own.patch("/api/settings", json={"settings": {"reminderDaysBefore": 999}}).status_code == 422
        assert own.get("/api/settings").json()["settings"]["external_channels"] == {"whatsapp": False, "sms": False, "email": False}
        assert own.get("/api/audit?action=settings.updated").json()["total"] >= 1


class TestUpcoming:
    def test_only_what_is_still_owed(self):
        own = register_owner()
        c = make_customer(own)
        u = portal_user(own, c["id"])
        d = make_debt(own, c["id"], amount=600, agreement={"type": "instalment", "frequency": "weekly", "instalmentCount": 3, "firstDueDate": add_days(T, 1)})
        pay(own, d["id"], 300)
        dash = [x for x in own.get("/api/dashboard").json()["upcoming"] if x["debt_id"] == d["id"]]
        assert [x["amount"] for x in dash] == [100]
        assert [x["amount"] for x in Portal(u).get("/summary").json()["upcoming"]] == [100, 200]
        n = q1("SELECT count(*)::int n FROM notifications WHERE business_id=%s AND type='upcoming_repayment' AND customer_id=%s", (own.bid, c["id"]))["n"]
        assert n == 0
        pay(own, d["id"], 300)
        assert Portal(u).get("/summary").json()["upcoming"] == []
