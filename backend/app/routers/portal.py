from typing import Optional

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..audit import audit_user
from ..db import q, q1, tx
from ..debt_service import TODAY_SQL, generate_reminders, get_balance, sync_statuses
from ..errors import forbidden, not_found
from ..payment_service import NewPayment, create_payment
from ..schemas import Phone, S, validate
from ..security import User, get_user, is_uuid
from ..util import read_body
from .debts import load_debt_detail
from .payments import attach_proofs, build_receipt, parse_payment, validate_proofs

router = APIRouter(prefix="/api/portal", tags=["portal"])


class Customer:
    def __init__(self, id, business_id, full_name, user: User):
        self.id, self.business_id, self.full_name, self.user = str(id), str(business_id), full_name, user


def get_customer(request: Request, user: User = Depends(get_user)) -> Customer:
    """Which customer record the signed-in user is acting as. Every portal query is then scoped by this customer id."""
    bid = request.headers.get("x-business-id")
    if bid and not is_uuid(bid):
        rows = []
    else:
        rows = q("""SELECT c.id, c.business_id, c.full_name FROM customers c JOIN businesses b ON b.id=c.business_id
                    WHERE c.user_id=%(u)s AND c.status<>'blocked' AND b.status='active' AND (%(b)s::uuid IS NULL OR c.business_id=%(b)s::uuid)""", {"u": user.id, "b": bid})
    if len(rows) != 1:
        raise forbidden("Select which business account to view" if rows else "No customer account found")
    r = rows[0]
    return Customer(r["id"], r["business_id"], r["full_name"], user)


@router.get("/summary")
def summary(c: Customer = Depends(get_customer)):
    sync_statuses(business_id=c.business_id)
    generate_reminders(c.business_id)
    p = {"c": c.id, "b": c.business_id}
    totals = q1("""SELECT COALESCE(sum(b.balance) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue')),0)::float AS outstanding,
                     COALESCE(sum(b.confirmed_paid),0)::float AS repaid, COALESCE(sum(b.pending_paid),0)::float AS pending,
                     count(*) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue'))::int AS active, count(*) FILTER (WHERE d.status='overdue')::int AS overdue
                   FROM debts d JOIN debt_balances b ON b.debt_id=d.id WHERE d.customer_id=%(c)s AND d.business_id=%(b)s""", p)
    upcoming = q(f"""SELECT o.due_date, o.remaining::float AS amount, d.id AS debt_id, d.reference FROM open_instalments o JOIN debts d ON d.id=o.debt_id
                     WHERE o.customer_id=%(c)s AND o.business_id=%(b)s AND o.due_date >= {TODAY_SQL} ORDER BY o.due_date LIMIT 5""", p)
    biz = q1("SELECT name,currency FROM businesses WHERE id=%s", (c.business_id,))
    unread = q1("SELECT count(*)::int n FROM notifications WHERE business_id=%(b)s AND customer_id=%(c)s AND read_at IS NULL", p)
    return {"business": biz, "customer": {"id": c.id, "fullName": c.full_name}, "totals": totals, "upcoming": upcoming, "unreadNotifications": unread["n"]}


@router.get("/debts")
def debts(c: Customer = Depends(get_customer)):
    sync_statuses(business_id=c.business_id)
    return q("""SELECT d.id,d.reference,d.description,d.original_amount::float,d.transaction_date,d.due_date,d.status,b.balance::float,b.confirmed_paid::float,cat.name AS category
                FROM debts d JOIN debt_balances b ON b.debt_id=d.id LEFT JOIN debt_categories cat ON cat.id=d.category_id
                WHERE d.customer_id=%s AND d.business_id=%s AND d.status<>'pending' ORDER BY d.transaction_date DESC""", (c.id, c.business_id))


@router.get("/debts/{did}")
def debt(did: str, c: Customer = Depends(get_customer)):
    d = load_debt_detail(c.business_id, did, for_customer=True)
    if str(d["customer_id"]) != c.id or d["status"] == "pending":
        raise not_found("Debt not found")
    s = q1("SELECT allow_customer_payment_submission, payment_methods FROM business_settings WHERE business_id=%s", (c.business_id,))
    return {**d, "canSubmitPayment": bool(s and s["allow_customer_payment_submission"]) and d["status"] in ("unpaid", "partially_paid", "overdue"),
            "paymentMethods": (s or {}).get("payment_methods") or []}


@router.get("/payments")
def payments(c: Customer = Depends(get_customer)):
    return q("""SELECT p.id,p.reference,p.amount::float,p.payment_date,p.method,p.status,p.source,p.decision_reason,d.reference AS debt_reference,d.id AS debt_id
                FROM payments p JOIN debts d ON d.id=p.debt_id WHERE p.customer_id=%s AND p.business_id=%s ORDER BY p.payment_date DESC, p.created_at DESC""", (c.id, c.business_id))


@router.get("/payments/{pid}/receipt")
def receipt(pid: str, c: Customer = Depends(get_customer)):
    return build_receipt(c.business_id, pid, c.id)


def _submit(c: Customer, fields: dict, files: list):
    b = parse_payment(fields)
    files = validate_proofs(files)
    st = q1("SELECT allow_customer_payment_submission FROM business_settings WHERE business_id=%s", (c.business_id,))
    if not (st and st["allow_customer_payment_submission"]):
        raise forbidden("This business does not accept payment submissions online")
    with tx() as db:  # customer submissions are ALWAYS pending until the business confirms
        r = create_payment(db, NewPayment(business_id=c.business_id, customer_id=c.id, debt_id=b.debtId, amount=b.amount, payment_date=b.paymentDate, method=b.method, notes=b.notes,
                                          idempotency_key=b.idempotencyKey, source="customer", user_id=c.user.id, actor_label=f"{c.user.full_name} (customer)",
                                          auto_confirm=False, ip=c.user.ip))
        if not r["replayed"]:
            attach_proofs(db, c.business_id, r["payment"]["id"], files)
    return r, get_balance(b.debtId)


@router.post("/payments")
async def submit_payment(request: Request, response: Response, c: Customer = Depends(get_customer)):
    fields, files = await read_body(request)
    r, bal = await run_in_threadpool(_submit, c, fields, files)
    response.status_code = 200 if r["replayed"] else 201
    p = r["payment"]
    return {"payment": {"id": p["id"], "reference": p["reference"], "status": p["status"]}, "balance": bal}


@router.get("/notifications")
def notifications(c: Customer = Depends(get_customer)):
    return q("SELECT id,type,title,body,link,created_at,(read_at IS NOT NULL) AS read FROM notifications WHERE business_id=%s AND customer_id=%s ORDER BY created_at DESC LIMIT 100", (c.business_id, c.id))


@router.post("/notifications/read-all")
def read_all(c: Customer = Depends(get_customer)):
    q("UPDATE notifications SET read_at=now() WHERE business_id=%s AND customer_id=%s AND read_at IS NULL", (c.business_id, c.id))
    return {"ok": True}


@router.post("/notifications/{nid}/read")
def read_one(nid: str, c: Customer = Depends(get_customer)):
    if is_uuid(nid):
        q("UPDATE notifications SET read_at=COALESCE(read_at,now()) WHERE id=%s AND business_id=%s AND customer_id=%s", (nid, c.business_id, c.id))
    return {"ok": True}


@router.get("/profile")
def profile(c: Customer = Depends(get_customer)):
    return q1("SELECT full_name,phone,email,address FROM customers WHERE id=%s", (c.id,))


class ProfilePatch(BaseModel):
    phone: Optional[Phone] = None
    address: Optional[S(0, 400)] = None


@router.patch("/profile")
def patch_profile(b: ProfilePatch, c: Customer = Depends(get_customer)):
    q("UPDATE customers SET phone=COALESCE(%s,phone), address=COALESCE(%s,address), updated_at=now() WHERE id=%s", (b.phone, b.address, c.id))
    with tx() as db:
        audit_user(db, c.business_id, c.user, "customer.profile_updated_by_customer", "customer", c.id, label_suffix=" (customer)")
    return {"ok": True}
