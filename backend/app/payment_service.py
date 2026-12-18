from dataclasses import dataclass

from .audit import audit
from .db import q, q1
from .debt_service import get_balance, lock_debt, next_reference
from .errors import HttpError, bad_request, conflict, not_found
from .notify import notify


@dataclass
class NewPayment:
    business_id: str
    debt_id: str
    amount: float
    payment_date: str
    method: str
    source: str  # 'staff' | 'customer'
    user_id: str
    actor_label: str
    auto_confirm: bool
    customer_id: str | None = None
    notes: str | None = None
    idempotency_key: str | None = None
    allow_duplicate: bool = False
    ip: str | None = None


def create_payment(db, p: NewPayment) -> dict:
    """Atomic: locks the debt row, validates against the live balance, then writes payment + audit + notifications."""
    if p.idempotency_key:
        dup = q1("SELECT * FROM payments WHERE business_id=%s AND idempotency_key=%s", (p.business_id, p.idempotency_key), db)
        if dup:
            return {"payment": dup, "replayed": True}
    debt = lock_debt(db, p.business_id, p.debt_id)
    if not debt:
        raise not_found("Debt not found")
    if p.idempotency_key:  # re-check under the lock: a concurrent request with the same key may have just committed
        dup = q1("SELECT * FROM payments WHERE business_id=%s AND idempotency_key=%s", (p.business_id, p.idempotency_key), db)
        if dup:
            return {"payment": dup, "replayed": True}
    if p.customer_id and str(debt["customer_id"]) != str(p.customer_id):
        raise not_found("Debt not found")
    if debt["status"] not in ("unpaid", "partially_paid", "overdue"):
        raise conflict(f"Payments cannot be recorded against a {debt['status'].replace('_', ' ')} debt")
    if not q1("SELECT 1 FROM business_settings WHERE business_id=%s AND %s = ANY(payment_methods)", (p.business_id, p.method), db):
        raise bad_request("Payment method is not enabled for this business")
    bal = get_balance(debt["id"], db)
    if p.amount > bal["balance"] + 1e-9:
        raise bad_request(f"Amount exceeds the outstanding balance ({bal['balance']:.2f})")

    if not p.allow_duplicate:
        recent = q1("""SELECT reference FROM payments WHERE debt_id=%s AND amount=%s AND method=%s AND payment_date=%s AND recorded_by=%s
                       AND status IN ('pending','confirmed') AND created_at > now() - interval '2 minutes'""",
                    (debt["id"], p.amount, p.method, p.payment_date, p.user_id), db)
        if recent:
            raise HttpError(409, f"This looks like a duplicate of {recent['reference']} submitted moments ago", "possible_duplicate")

    st = q1("SELECT reference_prefix FROM business_settings WHERE business_id=%s", (p.business_id,), db)
    reference = next_reference(db, p.business_id, "payments", f"{(st or {}).get('reference_prefix', 'TX')}-PAY")
    status = "confirmed" if p.auto_confirm else "pending"
    row = q1("""INSERT INTO payments(business_id,customer_id,debt_id,reference,amount,payment_date,method,status,source,recorded_by,decided_by,decided_at,notes,idempotency_key)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END,%s,%s) RETURNING *""",
             (p.business_id, debt["customer_id"], debt["id"], reference, p.amount, p.payment_date, p.method, status, p.source, p.user_id,
              p.user_id if status == "confirmed" else None, status == "confirmed", p.notes, p.idempotency_key), db)
    audit(db, business_id=p.business_id, user_id=p.user_id, actor=p.actor_label,
          action="payment.recorded_confirmed" if status == "confirmed" else "payment.recorded_pending", entity_type="payment", entity_id=row["id"],
          details={"reference": reference, "debt": debt["reference"], "amount": p.amount, "method": p.method, "source": p.source}, ip=p.ip)
    title = f"Payment confirmed: {reference}" if status == "confirmed" else f"Payment awaiting confirmation: {reference}"
    body = f"{p.amount:.2f} on {debt['reference']}"
    notify(db, p.business_id, "payment_confirmed" if status == "confirmed" else "payment_recorded",
           f"Payment recorded: {reference}" if status == "confirmed" else title, body, f"/app/payments/{row['id']}")
    if status == "confirmed":
        notify(db, p.business_id, "payment_confirmed", title, body, f"/portal/debts/{debt['id']}", customer_id=debt["customer_id"])
    return {"payment": row, "replayed": False, "debt_reference": debt["reference"]}


_NEXT = {"confirm": "confirmed", "reject": "rejected", "reverse": "reversed"}
_TITLES = {"confirmed": "Payment confirmed", "rejected": "Payment rejected", "reversed": "Payment reversed"}


def decide_payment(db, *, business_id: str, payment_id: str, action: str, reason: str | None, user_id: str, actor_label: str, ip: str | None = None) -> dict:
    p = q1("SELECT * FROM payments WHERE id=%s AND business_id=%s", (payment_id, business_id), db)
    if not p:
        raise not_found("Payment not found")
    debt = lock_debt(db, business_id, p["debt_id"])  # serialise against other payments on this debt
    cur = q1("SELECT status FROM payments WHERE id=%s FOR UPDATE", (p["id"],), db)
    nxt = _NEXT[action]
    allowed_from = "confirmed" if action == "reverse" else "pending"
    if cur["status"] != allowed_from:
        raise conflict(f"Only {allowed_from} payments can be {nxt}. This payment is {cur['status']}.")
    if action != "confirm" and not reason:
        raise bad_request("A reason is required")
    if action == "confirm":
        if debt["status"] in ("cancelled", "written_off"):
            raise conflict("This debt is closed")
        bal = get_balance(debt["id"], db)
        if p["amount"] > bal["balance"] + 1e-9:
            raise bad_request(f"Confirming would exceed the outstanding balance ({bal['balance']:.2f})")
    q("UPDATE payments SET status=%s, decided_by=%s, decided_at=now(), decision_reason=%s WHERE id=%s", (nxt, user_id, reason, p["id"]), db)
    audit(db, business_id=business_id, user_id=user_id, actor=actor_label, action=f"payment.{nxt}", entity_type="payment", entity_id=p["id"],
          details={"reference": p["reference"], "debt": debt["reference"], "amount": p["amount"], "reason": reason}, ip=ip)
    body = f"{p['reference']}: {p['amount']:.2f} on {debt['reference']}" + (f" — {reason}" if reason else "")
    t = f"payment_{nxt}"
    notify(db, business_id, t, f"{_TITLES[nxt]}: {p['reference']}", body, f"/portal/debts/{debt['id']}", customer_id=p["customer_id"])
    notify(db, business_id, t, f"{_TITLES[nxt]}: {p['reference']}", body, f"/app/payments/{p['id']}")
    return {**p, "status": nxt, "debt_id": debt["id"]}
