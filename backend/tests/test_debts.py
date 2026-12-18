from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import q, q1
from app.schedule import build_schedule

from .helpers import PDF, PNG, T, add_days, add_months, add_staff, category_id, debt_of, make_customer, make_debt, pay, raw, register_owner, uniq


@pytest.fixture(scope="module")
def o():
    return register_owner("Fin")


def _par(fn, n):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda i: fn(i), range(n)))


class TestCustomers:
    def test_crud_search_sort_paginate(self):
        own = register_owner()
        for n in ["Zed Zulkifli", "Amir Hamzah", "Mira Lim"]:
            assert own.post("/api/customers", json={"fullName": n, "phone": "012-345 6789"}).status_code == 201
        assert own.post("/api/customers", json={"fullName": "A", "phone": "123"}).status_code == 422
        assert own.post("/api/customers", json={"fullName": "Bad Phone", "phone": "abc-defgh"}).status_code == 422
        assert own.post("/api/customers", json={"fullName": "Bad Mail", "phone": "0123456789", "email": "nope"}).status_code == 422
        s = own.get("/api/customers?sort=name&dir=asc").json()
        assert [c["full_name"] for c in s["items"]] == ["Amir Hamzah", "Mira Lim", "Zed Zulkifli"]
        assert own.get("/api/customers?search=mira").json()["total"] == 1
        pg = own.get("/api/customers?pageSize=2&page=2").json()
        assert len(pg["items"]) == 1 and pg["total"] == 3
        up = own.patch(f"/api/customers/{s['items'][0]['id']}", json={"phone": "0111222333", "notes": "Prefers calls", "status": "inactive"}).json()
        assert up["phone"] == "0111222333" and up["status"] == "inactive"
        assert own.get("/api/audit?entityType=customer").json()["total"] >= 4

    def test_profile_totals(self, o):
        c = make_customer(o)
        d1 = make_debt(o, c["id"], amount=500)
        make_debt(o, c["id"], amount=300)
        pay(o, d1["id"], 120)
        p = o.get(f"/api/customers/{c['id']}").json()
        assert p["outstanding"] == 680 and p["total_repaid"] == 120 and len(p["debts"]) == 2 and len(p["payments"]) == 1

    def test_blocked_customer_gets_no_debts(self, o):
        c = make_customer(o, status="blocked")
        r = o.post("/api/debts", json={"customerId": c["id"], "description": "Blocked test", "amount": 10, "transactionDate": T, "agreement": {"type": "flexible"}})
        assert r.status_code == 400


class TestArrangements:
    def test_every_default_category_and_custom(self, o):
        c = make_customer(o)
        for name in ["Credit sale", "Service debt", "Personal loan", "Business loan", "Instalment transaction", "Other"]:
            d = make_debt(o, c["id"], categoryId=category_id(o, name), amount=100)
            assert d["category"] == name and d["status"] == "unpaid"
        cat = o.post("/api/categories", json={"name": f"Tuition {uniq()}"}).json()
        assert make_debt(o, c["id"], categoryId=cat["id"], amount=100)["category"] == cat["name"]

    def test_one_time(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=250, dueDate=add_days(T, 10), agreement={"type": "one_time", "firstDueDate": add_days(T, 10)})
        full = debt_of(o, d["id"])
        assert len(full["schedule"]) == 1 and full["schedule"][0]["amount"] == 250 and full["schedule"][0]["due_date"] == add_days(T, 10)
        assert full["due_date"] == add_days(T, 10)
        assert o.post("/api/debts", json={"customerId": c["id"], "description": "No date", "amount": 50, "transactionDate": T, "agreement": {"type": "one_time"}}).status_code == 400

    def test_instalments_sum_exactly(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=1000, agreement={"type": "instalment", "frequency": "monthly", "instalmentCount": 3, "firstDueDate": add_days(T, 5)})
        full = debt_of(o, d["id"])
        assert [s["amount"] for s in full["schedule"]] == [333.33, 333.33, 333.34]
        assert round(sum(s["amount"] for s in full["schedule"]), 2) == 1000
        assert full["due_date"] == full["schedule"][2]["due_date"]
        by_amt = make_debt(o, c["id"], amount=1000, agreement={"type": "instalment", "frequency": "weekly", "expectedAmount": 300, "firstDueDate": add_days(T, 7)})
        assert [s["amount"] for s in debt_of(o, by_amt["id"])["schedule"]] == [300, 300, 300, 100]
        cust = make_debt(o, c["id"], amount=500, agreement={"type": "instalment", "frequency": "custom", "customSchedule": [{"dueDate": add_days(T, 30), "amount": 200}, {"dueDate": add_days(T, 10), "amount": 300}]})
        assert [s["amount"] for s in debt_of(o, cust["id"])["schedule"]] == [300, 200]
        bad = o.post("/api/debts", json={"customerId": c["id"], "description": "Mismatch", "amount": 500, "transactionDate": T,
                                         "agreement": {"type": "instalment", "frequency": "custom", "customSchedule": [{"dueDate": add_days(T, 10), "amount": 100}]}})
        assert bad.status_code == 400

    def test_month_end_clamp(self):
        s = build_schedule(300, "2026-01-31", "monthly", 3)
        assert [i["due_date"] for i in s] == ["2026-01-31", "2026-02-28", "2026-03-31"]

    def test_flexible(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=800, agreement={"type": "flexible", "details": "Pay when able"})
        full = debt_of(o, d["id"])
        assert full["schedule"] == [] and full["due_date"] is None and full["status"] == "unpaid"
        pay(o, d["id"], 100)
        pay(o, d["id"], 37.5)
        assert debt_of(o, d["id"])["balance"] == 662.5

    def test_modify_keeps_history_schedules_remaining(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=1000, agreement={"type": "instalment", "frequency": "monthly", "instalmentCount": 5, "firstDueDate": add_days(T, 5)})
        pay(o, d["id"], 400)
        r = o.put(f"/api/debts/{d['id']}/agreement", json={"reason": "Customer asked for longer term", "agreement": {"type": "instalment", "frequency": "monthly", "instalmentCount": 3, "firstDueDate": add_days(T, 20)}})
        assert r.status_code == 200
        b = r.json()
        assert len(b["agreementHistory"]) == 2
        assert next(a for a in b["agreementHistory"] if not a["is_current"])["version"] == 1
        assert [s["amount"] for s in b["schedule"]] == [200, 200, 200]
        assert o.put(f"/api/debts/{d['id']}/agreement", json={"agreement": {"type": "flexible"}}).status_code == 422
        assert any(i["entity_id"] == d["id"] for i in o.get("/api/audit?action=agreement.modified").json()["items"])

    def test_no_invented_interest_or_fees(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=640)
        pay(o, d["id"], 40)
        full = debt_of(o, d["id"])
        assert full["balance"] == 600 and full["adjustments_total"] == 0
        q("UPDATE debts SET due_date=%s WHERE id=%s", (add_days(T, -30), d["id"]))
        later = debt_of(o, d["id"])
        assert later["status"] == "overdue" and later["balance"] == 600


class TestPayments:
    def test_partial_then_full(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=1000)
        assert d["status"] == "unpaid"
        r = pay(o, d["id"], 200)
        assert r.status_code == 201 and r.json()["balance"]["balance"] == 800
        assert debt_of(o, d["id"])["status"] == "partially_paid"
        assert pay(o, d["id"], 300).json()["balance"]["balance"] == 500
        assert pay(o, d["id"], 500).json()["balance"]["balance"] == 0
        full = debt_of(o, d["id"])
        assert full["status"] == "paid" and len(full["payments"]) == 3 and full["confirmed_paid"] == 1000
        assert pay(o, d["id"], 1).status_code == 409

    def test_validation(self, o):
        c = make_customer(o)
        d = make_debt(o, c["id"], amount=100)
        assert pay(o, d["id"], 100.01).status_code == 400
        assert pay(o, d["id"], 0).status_code == 422
        assert pay(o, d["id"], -5).status_code == 422
        assert pay(o, d["id"], 10.123).status_code == 422
        assert pay(o, d["id"], 10, paymentDate="2026-13-45").status_code == 422
        assert pay(o, d["id"], 10, paymentDate="yesterday").status_code == 422
        assert pay(o, d["id"], 10, method="bitcoin").status_code == 400
        assert pay(o, "not-a-uuid", 10).status_code == 422
        assert pay(o, "00000000-0000-4000-8000-000000000000", 10).status_code == 404
        assert debt_of(o, d["id"])["balance"] == 100

    def test_pending_does_not_reduce_balance(self):
        own = register_owner()
        staff = add_staff(own)
        own.patch("/api/settings", json={"settings": {"staffPaymentsNeedConfirmation": True}})
        c = make_customer(own)
        d = make_debt(own, c["id"], amount=500)
        p = pay(staff, d["id"], 200).json()["payment"]
        assert p["status"] == "pending"
        full = debt_of(own, d["id"])
        assert full["balance"] == 500 and full["pending_paid"] == 200 and full["status"] == "unpaid"
        assert staff.post(f"/api/payments/{p['id']}/confirm", json={}).status_code == 403
        assert own.post(f"/api/payments/{p['id']}/confirm", json={}).status_code == 200
        full = debt_of(own, d["id"])
        assert full["balance"] == 300 and full["pending_paid"] == 0 and full["status"] == "partially_paid"
        assert own.post(f"/api/payments/{p['id']}/confirm", json={}).status_code == 409
        assert pay(own, d["id"], 50).json()["payment"]["status"] == "confirmed"

    def test_reject_needs_reason(self):
        own = register_owner()
        staff = add_staff(own)
        own.patch("/api/settings", json={"settings": {"staffPaymentsNeedConfirmation": True}})
        d = make_debt(own, make_customer(own)["id"], amount=500)
        p = pay(staff, d["id"], 100).json()["payment"]
        assert own.post(f"/api/payments/{p['id']}/reject", json={}).status_code == 400
        assert own.post(f"/api/payments/{p['id']}/reject", json={"reason": "No such transfer found"}).status_code == 200
        full = debt_of(own, d["id"])
        assert full["balance"] == 500 and full["payments"][0]["status"] == "rejected" and "No such" in full["payments"][0]["decision_reason"]

    def test_reversal(self, o):
        d = make_debt(o, make_customer(o)["id"], amount=300)
        p1 = pay(o, d["id"], 100).json()["payment"]
        p2 = pay(o, d["id"], 200).json()["payment"]
        assert debt_of(o, d["id"])["status"] == "paid"
        assert o.post(f"/api/payments/{p2['id']}/reverse", json={}).status_code == 400
        rev = o.post(f"/api/payments/{p2['id']}/reverse", json={"reason": "Cheque bounced"})
        assert rev.status_code == 200 and rev.json()["balance"]["balance"] == 200
        full = debt_of(o, d["id"])
        assert full["status"] == "partially_paid" and len(full["payments"]) == 2
        assert next(p for p in full["payments"] if p["id"] == p2["id"])["status"] == "reversed"
        assert o.post(f"/api/payments/{p2['id']}/reverse", json={"reason": "again"}).status_code == 409
        assert o.post(f"/api/payments/{p1['id']}/reverse", json={"reason": "also wrong"}).status_code == 200
        assert debt_of(o, d["id"])["status"] == "unpaid"
        assert q1("SELECT count(*)::int n FROM payments WHERE id IN (%s,%s)", (p1["id"], p2["id"]))["n"] == 2
        assert any((a["details"] or {}).get("reason") == "Cheque bounced" for a in o.get("/api/audit?action=payment.reversed").json()["items"])

    def test_backend_is_source_of_truth(self, o):
        c = make_customer(o)
        r = o.post("/api/debts", json={"customerId": c["id"], "description": "Tamper", "amount": 100, "transactionDate": T, "agreement": {"type": "flexible"},
                                       "balance": 0, "status": "paid", "confirmed_paid": 100})
        assert r.status_code == 201 and r.json()["balance"] == 100 and r.json()["status"] == "unpaid"
        p = o.post("/api/payments", json={"debtId": r.json()["id"], "amount": 10, "paymentDate": T, "method": "cash", "status": "confirmed", "balance": 0, "allowDuplicate": True})
        assert p.json()["balance"]["balance"] == 90

    def test_balance_formula_and_opt_in_adjustments(self):
        own = register_owner()
        d = make_debt(own, make_customer(own)["id"], amount=1000)
        assert own.post(f"/api/debts/{d['id']}/adjustments", json={"kind": "fee", "amount": 25, "reason": "Late fee agreed"}).status_code == 403
        own.patch("/api/settings", json={"settings": {"allowAdjustments": True}})
        pay(own, d["id"], 300)
        adj = own.post(f"/api/debts/{d['id']}/adjustments", json={"kind": "fee", "amount": 25, "reason": "Late fee agreed with customer"})
        assert adj.status_code == 201 and adj.json()["balance"] == 725
        assert own.post(f"/api/debts/{d['id']}/adjustments", json={"kind": "discount", "amount": -75, "reason": "Goodwill discount"}).json()["balance"] == 650
        assert own.post(f"/api/debts/{d['id']}/adjustments", json={"kind": "discount", "amount": -5000, "reason": "Too big"}).status_code == 400
        staff = add_staff(own)
        assert staff.post(f"/api/debts/{d['id']}/adjustments", json={"kind": "fee", "amount": 5, "reason": "staff attempt"}).status_code == 403
        r = q1("SELECT original_amount,confirmed_paid,adjustments,balance FROM debt_balances WHERE debt_id=%s", (d["id"],))
        assert r["balance"] == r["original_amount"] - r["confirmed_paid"] + r["adjustments"]

    def test_lifecycle(self, o):
        c = make_customer(o)
        pend = make_debt(o, c["id"], startAsPending=True)
        assert pend["status"] == "pending"
        assert pay(o, pend["id"], 10).status_code == 409
        assert o.post(f"/api/debts/{pend['id']}/status", json={"action": "activate"}).json()["status"] == "unpaid"
        assert o.post(f"/api/debts/{pend['id']}/status", json={"action": "cancel"}).status_code == 400
        assert o.post(f"/api/debts/{pend['id']}/status", json={"action": "cancel", "reason": "Order cancelled"}).json()["status"] == "cancelled"
        d2 = make_debt(o, c["id"])
        pay(o, d2["id"], 10)
        assert o.post(f"/api/debts/{d2['id']}/status", json={"action": "cancel", "reason": "try"}).status_code == 409
        assert o.post(f"/api/debts/{d2['id']}/status", json={"action": "write_off", "reason": "Customer absconded"}).json()["status"] == "written_off"
        assert pay(o, d2["id"], 10).status_code == 409


class TestDuplicatesAndConcurrency:
    def test_idempotency_replay(self, o):
        d = make_debt(o, make_customer(o)["id"], amount=400)
        key = f"key-{uniq()}-abcdef"
        a, b = pay(o, d["id"], 100, idempotencyKey=key), pay(o, d["id"], 100, idempotencyKey=key)
        assert a.status_code == 201 and b.status_code == 200 and b.json()["replayed"] is True and b.json()["payment"]["id"] == a.json()["payment"]["id"]
        assert debt_of(o, d["id"])["balance"] == 300

    def test_simultaneous_same_key_single_payment(self, o):
        d = make_debt(o, make_customer(o)["id"], amount=400)
        key = f"race-{uniq()}-abcdef"
        rs = _par(lambda i: pay(o, d["id"], 100, idempotencyKey=key), 4)
        assert all(r.status_code in (200, 201) for r in rs), [r.text for r in rs]
        assert q1("SELECT count(*)::int n FROM payments WHERE debt_id=%s", (d["id"],))["n"] == 1

    def test_double_click_flagged(self, o):
        d = make_debt(o, make_customer(o)["id"], amount=400)
        base = {"debtId": d["id"], "amount": 50, "paymentDate": T, "method": "cash"}
        assert o.post("/api/payments", json=base).status_code == 201
        second = o.post("/api/payments", json=base)
        assert second.status_code == 409 and second.json()["code"] == "possible_duplicate"
        assert o.post("/api/payments", json={**base, "allowDuplicate": True}).status_code == 201

    def test_concurrent_cannot_overpay(self, o):
        d = make_debt(o, make_customer(o)["id"], amount=100)
        rs = _par(lambda i: pay(o, d["id"], 60, notes=f"r{i}"), 5)
        assert len([r for r in rs if r.status_code == 201]) == 1
        full = debt_of(o, d["id"])
        assert full["balance"] == 40 and full["confirmed_paid"] == 60


class TestOverdue:
    def test_one_time_overdue_flow(self):
        own = register_owner()
        c = make_customer(own)
        d = make_debt(own, c["id"], amount=400, transactionDate=add_days(T, -30), dueDate=add_days(T, -3), agreement={"type": "one_time", "firstDueDate": add_days(T, -3)})
        assert debt_of(own, d["id"])["status"] == "overdue"
        t = own.get("/api/dashboard").json()["totals"]
        assert t["overdue_count"] == 1 and t["overdue_amount"] == 400
        assert any(n["type"] == "debt_overdue" for n in own.get("/api/notifications").json()["items"])
        assert len(own.get("/api/reports/overdue").json()["rows"]) == 1
        pay(own, d["id"], 100)
        assert debt_of(own, d["id"])["status"] == "overdue"
        pay(own, d["id"], 300)
        full = debt_of(own, d["id"])
        assert full["status"] == "paid" and full["balance"] == 0

    def test_instalment_overdue_only_when_behind(self):
        own = register_owner()
        d = make_debt(own, make_customer(own)["id"], amount=900, transactionDate=add_months(T, -3),
                      agreement={"type": "instalment", "frequency": "monthly", "instalmentCount": 3, "firstDueDate": add_months(T, -2)})
        assert debt_of(own, d["id"])["status"] == "overdue"
        pay(own, d["id"], 600)
        assert debt_of(own, d["id"])["status"] == "partially_paid"
        assert [s["remaining"] for s in debt_of(own, d["id"])["schedule"]] == [0, 0, 300]

    def test_pending_does_not_cure_overdue_reversal_retriggers(self):
        own = register_owner()
        staff = add_staff(own)
        own.patch("/api/settings", json={"settings": {"staffPaymentsNeedConfirmation": True}})
        d = make_debt(own, make_customer(own)["id"], amount=200, dueDate=add_days(T, -2), agreement={"type": "one_time", "firstDueDate": add_days(T, -2)})
        p = pay(staff, d["id"], 200).json()["payment"]
        assert debt_of(own, d["id"])["status"] == "overdue"
        own.post(f"/api/payments/{p['id']}/confirm", json={})
        assert debt_of(own, d["id"])["status"] == "paid"
        own.post(f"/api/payments/{p['id']}/reverse", json={"reason": "Bounced"})
        assert debt_of(own, d["id"])["status"] == "overdue"

    def test_reminders_created_once(self):
        own = register_owner()
        c = make_customer(own)
        make_debt(own, c["id"], amount=300, dueDate=add_days(T, 2), agreement={"type": "one_time", "firstDueDate": add_days(T, 2)})
        assert any(x["type"] == "upcoming_repayment" for x in own.get("/api/notifications").json()["items"])
        sql = "SELECT count(*)::int n FROM notifications WHERE business_id=%s AND customer_id=%s AND type='upcoming_repayment'"
        assert q1(sql, (own.bid, c["id"]))["n"] == 1
        own.get("/api/notifications")
        assert q1(sql, (own.bid, c["id"]))["n"] == 1


class TestNotifications:
    def test_events_and_per_user_read_state(self):
        own = register_owner()
        staff = add_staff(own)
        c = make_customer(own)
        own.patch("/api/settings", json={"settings": {"staffPaymentsNeedConfirmation": True}})
        d = make_debt(own, c["id"], amount=500)
        p = pay(staff, d["id"], 100).json()["payment"]
        own.post(f"/api/payments/{p['id']}/reject", json={"reason": "Wrong amount"})
        own.put(f"/api/debts/{d['id']}/agreement", json={"reason": "New terms agreed", "agreement": {"type": "flexible"}})
        lst = own.get("/api/notifications").json()
        types = {n["type"] for n in lst["items"]}
        assert {"payment_recorded", "payment_rejected", "agreement_changed"} <= types
        assert lst["unread"] == len(lst["items"])
        own.post(f"/api/notifications/{lst['items'][0]['id']}/read")
        assert own.get("/api/notifications").json()["unread"] == lst["unread"] - 1
        assert staff.get("/api/notifications").json()["unread"] == lst["unread"]
        own.post("/api/notifications/read-all")
        assert own.get("/api/notifications?unread=true").json()["items"] == []


class TestUploads:
    def test_proof_upload_rules(self):
        own, other = register_owner(), register_owner()
        d = make_debt(own, make_customer(own)["id"], amount=300)
        data = {"debtId": d["id"], "amount": "50", "paymentDate": T, "method": "bank_transfer", "allowDuplicate": "true"}
        send = lambda name, buf, typ: own.form("POST", "/api/payments", data=data, files={"proof": (name, buf, typ)})  # noqa: E731
        ok = send("slip.png", PNG, "image/png")
        assert ok.status_code == 201, ok.text
        pm = own.get(f"/api/payments/{ok.json()['payment']['id']}").json()
        assert len(pm["files"]) == 1
        f = own.get(f"/api/payments/{pm['id']}/files/{pm['files'][0]['id']}")
        assert f.status_code == 200 and f.headers["content-type"] == "image/png"
        assert other.get(f"/api/payments/{pm['id']}/files/{pm['files'][0]['id']}").status_code == 404
        assert send("evil.exe", b"MZ....", "application/x-msdownload").status_code == 400
        assert send("fake.png", b"<script>alert(1)</script>", "image/png").status_code == 400
        assert send("slip.pdf", PDF, "application/pdf").status_code == 201
        assert send("big.png", PNG + bytes(6 * 1024 * 1024), "image/png").status_code == 400
        assert q1("SELECT count(*)::int n FROM payments WHERE debt_id=%s", (d["id"],))["n"] == 2

    def test_customer_photo(self):
        own, other = register_owner(), register_owner()
        c = make_customer(own)
        put = lambda consent=None: own.form("PUT", f"/api/customers/{c['id']}/photo", data={"consent": consent} if consent else {}, files={"photo": ("p.png", PNG, "image/png")})  # noqa: E731
        assert put().status_code == 400
        assert put("true").status_code == 200
        assert own.get(f"/api/customers/{c['id']}/photo").status_code == 200
        assert other.get(f"/api/customers/{c['id']}/photo").status_code == 404
        assert raw("GET", f"/api/customers/{c['id']}/photo").status_code == 401
        assert own.get(f"/api/customers/{c['id']}").json()["has_photo"] is True
        own.delete(f"/api/customers/{c['id']}/photo")
        assert own.get(f"/api/customers/{c['id']}").json()["has_photo"] is False

    def test_debt_documents(self, o):
        d = make_debt(o, make_customer(o)["id"])
        up = o.form("POST", f"/api/debts/{d['id']}/attachments", files={"files": ("agreement.pdf", PDF, "application/pdf")})
        assert up.status_code == 201
        full = debt_of(o, d["id"])
        assert len(full["attachments"]) == 1
        assert o.get(f"/api/debts/{d['id']}/attachments/{full['attachments'][0]['id']}").status_code == 200


class TestAudit:
    def test_append_only(self):
        own = register_owner()
        d = make_debt(own, make_customer(own)["id"])
        pay(own, d["id"], 10)
        log = own.get("/api/audit").json()
        actions = {i["action"] for i in log["items"]}
        assert {"customer.created", "debt.created", "payment.recorded_confirmed"} <= actions
        assert all(i["actor"] and i["created_at"] for i in log["items"])
        with pytest.raises(Exception, match="append-only"):
            q("UPDATE audit_logs SET action=%s WHERE business_id=%s", ("tampered", own.bid))
        with pytest.raises(Exception, match="append-only"):
            q("DELETE FROM audit_logs WHERE business_id=%s", (own.bid,))
