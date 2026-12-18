from typing import Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError

from .. import storage
from ..db import q, q1, tx
from ..debt_service import get_balance, sync_statuses
from ..errors import HttpError, bad_request, not_found
from ..payment_service import NewPayment, create_payment, decide_payment
from ..pdf import receipt_pdf
from ..schemas import DateStr, Money, S, validate
from ..security import Ctx, is_uuid, need
from ..util import read_body

router = APIRouter(prefix="/api/payments", tags=["payments"])

COLS = """p.id,p.reference,p.amount::float,p.payment_date,p.method,p.status,p.source,p.notes,p.decision_reason,p.created_at,p.decided_at,
  d.id AS debt_id,d.reference AS debt_reference,c.id AS customer_id,c.full_name AS customer_name,u.full_name AS recorded_by_name,
  (SELECT count(*)::int FROM payment_attachments pa WHERE pa.payment_id=p.id) AS attachments"""
FROM = "FROM payments p JOIN debts d ON d.id=p.debt_id JOIN customers c ON c.id=p.customer_id LEFT JOIN users u ON u.id=p.recorded_by"


class PayFilter(BaseModel):
    status: Optional[Literal["pending", "confirmed", "rejected", "reversed"]] = None
    method: Optional[S(0, 40)] = None
    customerId: Optional[str] = None
    debtId: Optional[str] = None
    from_: Optional[DateStr] = None
    to: Optional[DateStr] = None
    search: Optional[S(0, 100)] = None
    page: int = 1
    pageSize: int = 20


@router.get("")
def list_payments(request: Request, ctx: Ctx = Depends(need("payments.view"))):
    qp = dict(request.query_params)
    if "from" in qp:
        qp["from_"] = qp.pop("from")
    f = validate(PayFilter, qp)
    if f.page < 1 or not 1 <= f.pageSize <= 100 or any(x and not is_uuid(x) for x in (f.customerId, f.debtId)):
        raise HttpError(422, "Validation failed", "validation", [{"path": "query", "message": "Invalid filter"}])
    where, p = ["p.business_id=%(bid)s"], {"bid": ctx.business_id}
    for col, val in (("p.status", f.status), ("p.method", f.method), ("p.customer_id", f.customerId), ("p.debt_id", f.debtId)):
        if val:
            p[col.split(".")[1]] = val
            where.append(f"{col}=%({col.split('.')[1]})s")
    if f.from_:
        p["from"] = f.from_
        where.append("p.payment_date>=%(from)s")
    if f.to:
        p["to"] = f.to
        where.append("p.payment_date<=%(to)s")
    if f.search:
        p["s"] = f"%{f.search}%"
        where.append("(p.reference ILIKE %(s)s OR c.full_name ILIKE %(s)s OR d.reference ILIKE %(s)s)")
    w = " AND ".join(where)
    total = q1(f"SELECT count(*)::int n {FROM} WHERE {w}", p)
    items = q(f"SELECT {COLS} {FROM} WHERE {w} ORDER BY p.payment_date DESC, p.created_at DESC LIMIT {f.pageSize} OFFSET {(f.page - 1) * f.pageSize}", p)
    return {"items": items, "total": total["n"], "page": f.page, "pageSize": f.pageSize}


class PaymentIn(BaseModel):
    debtId: str
    amount: Money
    paymentDate: DateStr
    method: S(2, 40)
    notes: Optional[S(0, 1000)] = None
    idempotencyKey: Optional[S(8, 100)] = None
    allowDuplicate: Optional[bool] = None


def parse_payment(fields: dict) -> PaymentIn:
    """Multipart sends everything as strings, so coerce amount / allowDuplicate before validating."""
    d = dict(fields)
    if isinstance(d.get("amount"), str):
        try:
            d["amount"] = float(d["amount"])
        except ValueError:
            raise HttpError(422, "Validation failed", "validation", [{"path": "amount", "message": "Must be a number"}])
    if isinstance(d.get("allowDuplicate"), str):
        d["allowDuplicate"] = d["allowDuplicate"] == "true"
    p = validate(PaymentIn, d)
    if not is_uuid(p.debtId):
        raise HttpError(422, "Validation failed", "validation", [{"path": "debtId", "message": "Invalid id"}])
    return p


def attach_proofs(db, business_id: str, payment_id, files: list):
    for _, name, mime, data in files:
        rel = storage.save_file(business_id, "payments", name, mime, data)
        q("INSERT INTO payment_attachments(business_id,payment_id,file_path,original_name,mime_type,size_bytes) VALUES(%s,%s,%s,%s,%s,%s)",
          (business_id, payment_id, rel, name[:200], mime, len(data)), db)


def validate_proofs(files: list) -> list:
    files = [f for f in files if f[0] == "proof"]
    if len(files) > 3:
        raise bad_request("Too many files (max 3)")
    for _, name, mime, data in files:
        storage.validate_upload(name, mime, data)
    return files


def _record(ctx: Ctx, fields: dict, files: list, idem_header: str | None):
    b = parse_payment(fields)
    files = validate_proofs(files)
    with tx() as c:
        st = q1("SELECT staff_payments_need_confirmation FROM business_settings WHERE business_id=%s", (ctx.business_id,), c)
        auto = not (st and st["staff_payments_need_confirmation"] and not ctx.has("payments.confirm"))
        r = create_payment(c, NewPayment(business_id=ctx.business_id, debt_id=b.debtId, amount=b.amount, payment_date=b.paymentDate, method=b.method, source="staff",
                                         user_id=ctx.user.id, actor_label=ctx.user.full_name, auto_confirm=auto, notes=b.notes,
                                         idempotency_key=b.idempotencyKey or idem_header or None, allow_duplicate=bool(b.allowDuplicate), ip=ctx.user.ip))
        if not r["replayed"]:
            attach_proofs(c, ctx.business_id, r["payment"]["id"], files)
    sync_statuses(debt_id=b.debtId)
    return r, get_balance(b.debtId)


@router.post("")
async def record_payment(request: Request, response: Response, ctx: Ctx = Depends(need("payments.record"))):
    fields, files = await read_body(request)
    r, bal = await run_in_threadpool(_record, ctx, fields, files, request.headers.get("idempotency-key"))
    response.status_code = 200 if r["replayed"] else 201
    return {"payment": r["payment"], "replayed": r["replayed"], "balance": bal}


@router.get("/{pid}")
def get_payment(pid: str, ctx: Ctx = Depends(need("payments.view"))):
    p = q1(f"SELECT {COLS} {FROM} WHERE p.id=%s AND p.business_id=%s", (pid, ctx.business_id)) if is_uuid(pid) else None
    if not p:
        raise not_found("Payment not found")
    return {**p, "files": q("SELECT id,original_name,mime_type,size_bytes FROM payment_attachments WHERE payment_id=%s", (p["id"],))}


class DecisionIn(BaseModel):
    reason: Optional[S(3, 500)] = None


def _decide(action: str):
    perm = "payments.reverse" if action == "reverse" else "payments.confirm"

    def handler(pid: str, b: DecisionIn | None = None, ctx: Ctx = Depends(need(perm))):
        if not is_uuid(pid):
            raise not_found("Payment not found")
        with tx() as c:
            out = decide_payment(c, business_id=ctx.business_id, payment_id=pid, action=action, reason=(b.reason if b else None),
                                 user_id=ctx.user.id, actor_label=ctx.user.full_name, ip=ctx.user.ip)
        debt_id = str(out["debt_id"])
        sync_statuses(debt_id=debt_id)
        return {"payment": {"id": out["id"], "status": out["status"]}, "balance": get_balance(debt_id)}
    return handler


for _a in ("confirm", "reject", "reverse"):
    router.post(f"/{{pid}}/{_a}")(_decide(_a))


@router.get("/{pid}/files/{fid}")
def get_proof(pid: str, fid: str, ctx: Ctx = Depends(need("payments.view"))):
    f = q1("SELECT * FROM payment_attachments WHERE id=%s AND payment_id=%s AND business_id=%s", (fid, pid, ctx.business_id)) if is_uuid(fid) and is_uuid(pid) else None
    if not f:
        raise not_found("File not found")
    return Response(storage.read_file(f["file_path"]), media_type=f["mime_type"],
                    headers={"X-Content-Type-Options": "nosniff", "Content-Disposition": f"inline; filename=\"{quote(f['original_name'])}\""})


def build_receipt(business_id: str, payment_id: str, customer_id: str | None = None) -> Response:
    r = q1("""SELECT p.reference,p.payment_date,p.amount::float,p.method,p.status,c.full_name,c.id AS cid,d.reference AS debt_ref,d.description,d.id AS debt_id,
              b.name AS business,b.currency,u.full_name AS rec FROM payments p JOIN debts d ON d.id=p.debt_id JOIN customers c ON c.id=p.customer_id
              JOIN businesses b ON b.id=p.business_id LEFT JOIN users u ON u.id=p.recorded_by WHERE p.id=%s AND p.business_id=%s""", (payment_id, business_id)) if is_uuid(payment_id) else None
    if not r or (customer_id and str(r["cid"]) != str(customer_id)):
        raise not_found("Receipt not found")
    if r["status"] != "confirmed":
        raise bad_request("Receipts are only available for confirmed payments")
    bal = get_balance(r["debt_id"])
    return receipt_pdf({"business": r["business"], "reference": r["reference"], "date": r["payment_date"], "customer": r["full_name"], "debt_ref": r["debt_ref"],
                        "description": r["description"], "amount": r["amount"], "method": r["method"], "balance": bal["balance"], "currency": r["currency"],
                        "recorded_by": None if customer_id else r["rec"]})


@router.get("/{pid}/receipt")
def receipt(pid: str, ctx: Ctx = Depends(need("payments.view"))):
    return build_receipt(ctx.business_id, pid)
