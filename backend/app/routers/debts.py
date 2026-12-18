from typing import Annotated, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import storage
from ..agreements import AgreementIn, allocate_schedule, write_agreement
from ..audit import audit_ctx
from ..db import q, q1, tx
from ..debt_service import get_balance, lock_debt, next_reference, sync_statuses
from ..errors import HttpError, bad_request, conflict, forbidden, not_found
from ..notify import notify
from ..schemas import DateStr, Money, S, SignedMoney
from ..security import Ctx, is_uuid, need, owner_only
from ..util import read_body

router = APIRouter(prefix="/api/debts", tags=["debts"])
categories_router = APIRouter(prefix="/api/categories", tags=["categories"])


# ---------- categories ----------
class CatIn(BaseModel):
    name: S(2, 60)


class CatPatch(BaseModel):
    name: Optional[S(2, 60)] = None
    active: Optional[bool] = None


@categories_router.get("")
def list_categories(ctx: Ctx = Depends(need("debts.view", "debts.create"))):
    return q("SELECT id,name,active FROM debt_categories WHERE business_id=%s ORDER BY name", (ctx.business_id,))


@categories_router.post("", status_code=201)
def create_category(b: CatIn, ctx: Ctx = Depends(owner_only)):
    with tx() as c:
        r = q1("INSERT INTO debt_categories(business_id,name) VALUES(%s,%s) RETURNING id,name,active", (ctx.business_id, b.name), c)
        audit_ctx(c, ctx, "category.created", "debt_category", r["id"], b.model_dump())
    return r


@categories_router.patch("/{cid}")
def patch_category(cid: str, b: CatPatch, ctx: Ctx = Depends(owner_only)):
    r = q1("UPDATE debt_categories SET name=COALESCE(%s,name), active=COALESCE(%s,active) WHERE id=%s AND business_id=%s RETURNING id,name,active",
           (b.name, b.active, cid, ctx.business_id)) if is_uuid(cid) else None
    if not r:
        raise not_found("Category not found")
    with tx() as c:
        audit_ctx(c, ctx, "category.updated", "debt_category", r["id"], b.model_dump(exclude_none=True))
    return r


# ---------- debts ----------
LIST_COLS = """d.id,d.reference,d.description,d.original_amount::float,d.transaction_date,d.due_date,d.status,d.created_at,
  b.balance::float,b.confirmed_paid::float,b.pending_paid::float,c.id AS customer_id,c.full_name AS customer_name,cat.name AS category,ra.type AS agreement_type"""
LIST_FROM = """FROM debts d JOIN debt_balances b ON b.debt_id=d.id JOIN customers c ON c.id=d.customer_id
  LEFT JOIN debt_categories cat ON cat.id=d.category_id LEFT JOIN repayment_agreements ra ON ra.debt_id=d.id AND ra.is_current"""


class DebtFilter(BaseModel):
    search: Optional[S(0, 100)] = None
    status: Optional[Literal["unpaid", "partially_paid", "paid", "overdue", "pending", "cancelled", "written_off", "active"]] = None
    customerId: Optional[UUID] = None
    categoryId: Optional[UUID] = None
    from_: Optional[DateStr] = None
    to: Optional[DateStr] = None
    sort: Literal["date", "due", "balance", "amount"] = "date"
    dir: Literal["asc", "desc"] = "desc"
    page: int = 1
    pageSize: int = 20


@router.get("")
def list_debts(request: Request, ctx: Ctx = Depends(need("debts.view"))):
    qp = dict(request.query_params)
    if "from" in qp:
        qp["from_"] = qp.pop("from")
    from ..schemas import validate
    f = validate(DebtFilter, qp)
    if f.page < 1 or not 1 <= f.pageSize <= 100:
        raise HttpError(422, "Validation failed", "validation", [{"path": "pageSize", "message": "Invalid pagination"}])
    sync_statuses(business_id=ctx.business_id)
    where, p = ["d.business_id=%(bid)s"], {"bid": ctx.business_id}
    if f.search:
        p["s"] = f"%{f.search}%"
        where.append("(d.reference ILIKE %(s)s OR d.description ILIKE %(s)s OR c.full_name ILIKE %(s)s)")
    if f.status == "active":
        where.append("d.status IN ('unpaid','partially_paid','overdue')")
    elif f.status:
        p["st"] = f.status
        where.append("d.status=%(st)s")
    if f.customerId:
        p["cu"] = str(f.customerId)
        where.append("d.customer_id=%(cu)s")
    if f.categoryId:
        p["ca"] = str(f.categoryId)
        where.append("d.category_id=%(ca)s")
    if f.from_:
        p["from"] = f.from_
        where.append("d.transaction_date>=%(from)s")
    if f.to:
        p["to"] = f.to
        where.append("d.transaction_date<=%(to)s")
    order = {"date": "d.transaction_date", "due": "d.due_date", "balance": "b.balance", "amount": "d.original_amount"}[f.sort]
    w = " AND ".join(where)
    total = q1(f"SELECT count(*)::int n {LIST_FROM} WHERE {w}", p)
    items = q(f"SELECT {LIST_COLS} {LIST_FROM} WHERE {w} ORDER BY {order} {'ASC' if f.dir == 'asc' else 'DESC'} NULLS LAST, d.created_at DESC "
              f"LIMIT {f.pageSize} OFFSET {(f.page - 1) * f.pageSize}", p)
    return {"items": items, "total": total["n"], "page": f.page, "pageSize": f.pageSize}


class DebtIn(BaseModel):
    customerId: UUID
    categoryId: Optional[UUID] = None
    description: S(2, 300)
    amount: Money
    transactionDate: DateStr
    dueDate: Optional[DateStr] = None
    notes: Optional[S(0, 2000)] = None
    startAsPending: bool = False
    agreement: AgreementIn


@router.post("", status_code=201)
def create_debt(b: DebtIn, ctx: Ctx = Depends(need("debts.create"))):
    with tx() as c:
        cust = q1("SELECT id,status FROM customers WHERE id=%s AND business_id=%s", (str(b.customerId), ctx.business_id), c)
        if not cust:
            raise bad_request("Customer not found in this business")
        if cust["status"] == "blocked":
            raise bad_request("This customer is blocked")
        if b.categoryId and not q1("SELECT 1 FROM debt_categories WHERE id=%s AND business_id=%s AND active", (str(b.categoryId), ctx.business_id), c):
            raise bad_request("Category not found")
        st = q1("SELECT reference_prefix FROM business_settings WHERE business_id=%s", (ctx.business_id,), c)
        ref = next_reference(c, ctx.business_id, "debts", (st or {}).get("reference_prefix", "TX"))
        d = q1("""INSERT INTO debts(business_id,customer_id,category_id,reference,description,original_amount,transaction_date,due_date,notes,status,created_by)
                  VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
               (ctx.business_id, str(b.customerId), str(b.categoryId) if b.categoryId else None, ref, b.description, b.amount, b.transactionDate, b.dueDate,
                b.notes, "pending" if b.startAsPending else "unpaid", ctx.user.id), c)
        ag = write_agreement(c, business_id=ctx.business_id, debt_id=d["id"], a=b.agreement, schedule_total=b.amount, paid_baseline=0,
                             user_id=ctx.user.id, debt_due_date=b.dueDate)
        q("UPDATE debts SET due_date=%s WHERE id=%s", (ag["due_date"], d["id"]), c)
        audit_ctx(c, ctx, "debt.created", "debt", d["id"], {"reference": ref, "amount": b.amount, "customerId": str(b.customerId), "agreement": b.agreement.type})
        notify(c, ctx.business_id, "debt_created", f"New record: {ref}", f"{b.description} — {b.amount:.2f}", f"/portal/debts/{d['id']}", customer_id=str(b.customerId))
    sync_statuses(debt_id=str(d["id"]))
    return q1(f"SELECT {LIST_COLS} {LIST_FROM} WHERE d.id=%s", (d["id"],))


def load_debt_detail(business_id: str, debt_id: str, for_customer: bool = False) -> dict:
    if not is_uuid(debt_id):
        raise not_found("Debt not found")
    sync_statuses(debt_id=debt_id)
    d = q1(f"""SELECT {LIST_COLS}, d.notes, d.created_by, u.full_name AS created_by_name, b.adjustments::float AS adjustments_total
               {LIST_FROM} LEFT JOIN users u ON u.id=d.created_by WHERE d.id=%s AND d.business_id=%s""", (debt_id, business_id))
    if not d:
        raise not_found("Debt not found")
    agreements = q("""SELECT id,version,type,frequency,expected_amount::float,instalment_count,first_due_date,final_due_date,details,is_current,change_reason,
                      paid_baseline::float,created_at,superseded_at FROM repayment_agreements WHERE debt_id=%s ORDER BY version DESC""", (debt_id,))
    current = next((a for a in agreements if a["is_current"]), None)
    sched = q("SELECT seq,due_date,amount::float FROM scheduled_repayments WHERE agreement_id=%s ORDER BY seq", (current["id"],)) if current else []
    schedule = allocate_schedule(sched, max(0, d["confirmed_paid"] - (current["paid_baseline"] if current else 0)))
    payments = q("""SELECT p.id,p.reference,p.amount::float,p.payment_date,p.method,p.status,p.source,p.notes,p.decision_reason,p.created_at,
                    (SELECT count(*)::int FROM payment_attachments pa WHERE pa.payment_id=p.id) AS attachments, u.full_name AS recorded_by_name
                    FROM payments p LEFT JOIN users u ON u.id=p.recorded_by WHERE p.debt_id=%s ORDER BY p.payment_date DESC, p.created_at DESC""", (debt_id,))
    adjustments = q("SELECT id,kind,amount::float,reason,status,created_at FROM adjustments WHERE debt_id=%s ORDER BY created_at DESC", (debt_id,))
    attachments = q("SELECT id,original_name,mime_type,size_bytes,created_at FROM debt_attachments WHERE debt_id=%s ORDER BY created_at", (debt_id,))
    out = {**d, "agreement": current, "agreementHistory": agreements, "schedule": schedule, "payments": payments, "adjustments": adjustments, "attachments": attachments}
    if for_customer:
        for k in ("created_by", "created_by_name", "notes"):
            out.pop(k, None)
        out["agreementHistory"] = []
        out["payments"] = [{k: v for k, v in p.items() if k != "recorded_by_name"} for p in payments]
    return out


@router.get("/{did}")
def get_debt(did: str, ctx: Ctx = Depends(need("debts.view"))):
    return load_debt_detail(ctx.business_id, did)


class DebtPatch(BaseModel):
    description: Optional[S(2, 300)] = None
    notes: Optional[S(0, 2000)] = None
    categoryId: Optional[UUID] = None
    transactionDate: Optional[DateStr] = None
    dueDate: Optional[DateStr] = None


@router.patch("/{did}")
def patch_debt(did: str, b: DebtPatch, ctx: Ctx = Depends(need("debts.edit"))):
    sent = b.model_fields_set
    with tx() as c:
        d = lock_debt(c, ctx.business_id, did) if is_uuid(did) else None
        if not d:
            raise not_found("Debt not found")
        if b.categoryId and not q1("SELECT 1 FROM debt_categories WHERE id=%s AND business_id=%s", (str(b.categoryId), ctx.business_id), c):
            raise bad_request("Category not found")
        q("""UPDATE debts SET description=COALESCE(%s,description), notes=COALESCE(%s,notes), category_id=CASE WHEN %s::boolean THEN %s ELSE category_id END,
             transaction_date=COALESCE(%s,transaction_date), due_date=CASE WHEN %s::boolean THEN %s ELSE due_date END, updated_at=now() WHERE id=%s AND business_id=%s""",
          (b.description, b.notes, "categoryId" in sent, str(b.categoryId) if b.categoryId else None, b.transactionDate, "dueDate" in sent, b.dueDate, d["id"], ctx.business_id), c)
        audit_ctx(c, ctx, "debt.updated", "debt", d["id"], {"reference": d["reference"], "changes": b.model_dump(exclude_unset=True, mode="json")})
    sync_statuses(debt_id=did)
    return load_debt_detail(ctx.business_id, did)


class AgreementChange(BaseModel):
    agreement: AgreementIn
    reason: S(3, 500)


@router.put("/{did}/agreement")
def change_agreement(did: str, b: AgreementChange, ctx: Ctx = Depends(need("debts.edit"))):
    """Old versions are kept. The new schedule covers the remaining balance; paid_baseline records what was already paid."""
    with tx() as c:
        d = lock_debt(c, ctx.business_id, did) if is_uuid(did) else None
        if not d:
            raise not_found("Debt not found")
        if d["status"] in ("paid", "cancelled", "written_off"):
            raise conflict(f"A {d['status'].replace('_', ' ')} debt cannot be re-arranged")
        bal = get_balance(d["id"], c)
        if bal["balance"] <= 0:
            raise conflict("Nothing is outstanding on this debt")
        ag = write_agreement(c, business_id=ctx.business_id, debt_id=d["id"], a=b.agreement, schedule_total=bal["balance"], paid_baseline=bal["confirmed_paid"],
                             user_id=ctx.user.id, reason=b.reason, debt_due_date=None)
        q("UPDATE debts SET due_date=%s, updated_at=now() WHERE id=%s", (ag["due_date"], d["id"]), c)
        audit_ctx(c, ctx, "agreement.modified", "debt", d["id"], {"reference": d["reference"], "version": ag["version"], "type": b.agreement.type, "reason": b.reason})
        notify(c, ctx.business_id, "agreement_changed", f"Repayment arrangement changed: {d['reference']}", None, f"/app/debts/{d['id']}")
        notify(c, ctx.business_id, "agreement_changed", f"Your repayment arrangement was updated: {d['reference']}", None, f"/portal/debts/{d['id']}", customer_id=d["customer_id"])
    sync_statuses(debt_id=did)
    return load_debt_detail(ctx.business_id, did)


class StatusIn(BaseModel):
    action: Literal["activate", "cancel", "write_off"]
    reason: Optional[S(3, 500)] = None


@router.post("/{did}/status")
def change_status(did: str, b: StatusIn, ctx: Ctx = Depends(need("debts.edit"))):
    if b.action == "write_off" and ctx.role != "owner":
        raise forbidden("Only the owner can write off a debt")
    if b.action != "activate" and not b.reason:
        raise bad_request("A reason is required")
    with tx() as c:
        d = lock_debt(c, ctx.business_id, did) if is_uuid(did) else None
        if not d:
            raise not_found("Debt not found")
        bal = get_balance(d["id"], c)
        closed = d["status"] in ("paid", "cancelled", "written_off")
        if b.action == "activate":
            if d["status"] != "pending":
                raise conflict("Only pending debts can be activated")
            q("UPDATE debts SET status='unpaid', updated_at=now() WHERE id=%s", (d["id"],), c)
        elif b.action == "cancel":
            if closed:
                raise conflict("This debt is already closed")
            if bal["confirmed_paid"] > 0:
                raise conflict("A debt with confirmed payments cannot be cancelled; reverse the payments first or write it off")
            q("UPDATE debts SET status='cancelled', updated_at=now() WHERE id=%s", (d["id"],), c)
        else:
            if closed:
                raise conflict("This debt is already closed")
            q("UPDATE debts SET status='written_off', updated_at=now() WHERE id=%s", (d["id"],), c)
        audit_ctx(c, ctx, f"debt.{b.action}", "debt", d["id"], {"reference": d["reference"], "reason": b.reason, "balance": bal["balance"]})
    sync_statuses(debt_id=did)
    return load_debt_detail(ctx.business_id, did)


class AdjustmentIn(BaseModel):
    kind: Literal["discount", "fee", "correction", "other"]
    amount: SignedMoney
    reason: S(3, 500)


@router.post("/{did}/adjustments", status_code=201)
def add_adjustment(did: str, b: AdjustmentIn, ctx: Ctx = Depends(owner_only)):
    """Only when the owner enabled adjustments in settings. Never automatic; interest/fees are never invented."""
    with tx() as c:
        s = q1("SELECT allow_adjustments FROM business_settings WHERE business_id=%s", (ctx.business_id,), c)
        if not (s and s["allow_adjustments"]):
            raise forbidden("Adjustments are disabled. Enable them in business settings first.")
        d = lock_debt(c, ctx.business_id, did) if is_uuid(did) else None
        if not d:
            raise not_found("Debt not found")
        if d["status"] in ("cancelled", "written_off"):
            raise conflict("This debt is closed")
        bal = get_balance(d["id"], c)
        if bal["balance"] + b.amount < 0:
            raise bad_request("Adjustment would make the balance negative")
        a = q1("INSERT INTO adjustments(business_id,debt_id,kind,amount,reason,status,created_by,decided_by,decided_at) VALUES(%s,%s,%s,%s,%s,'approved',%s,%s,now()) RETURNING id",
               (ctx.business_id, d["id"], b.kind, b.amount, b.reason, ctx.user.id, ctx.user.id), c)
        audit_ctx(c, ctx, "adjustment.approved", "debt", d["id"], {"reference": d["reference"], "adjustmentId": a["id"], **b.model_dump()})
    sync_statuses(debt_id=did)
    return load_debt_detail(ctx.business_id, did)


# ---------- supporting documents ----------
def _add_attachments(ctx: Ctx, did: str, files: list):
    d = q1("SELECT id,reference FROM debts WHERE id=%s AND business_id=%s", (did, ctx.business_id)) if is_uuid(did) else None
    if not d:
        raise not_found("Debt not found")
    files = [f for f in files if f[0] == "files"]
    if not files:
        raise bad_request("No file uploaded")
    if len(files) > 5:
        raise bad_request("Too many files (max 5)")
    for _, name, mime, data in files:  # validate every file first so a bad one stores nothing
        storage.validate_upload(name, mime, data)
    for _, name, mime, data in files:
        rel = storage.save_file(ctx.business_id, "debts", name, mime, data)
        q("INSERT INTO debt_attachments(business_id,debt_id,file_path,original_name,mime_type,size_bytes,uploaded_by) VALUES(%s,%s,%s,%s,%s,%s,%s)",
          (ctx.business_id, d["id"], rel, name[:200], mime, len(data), ctx.user.id))
    with tx() as c:
        audit_ctx(c, ctx, "debt.attachment_added", "debt", d["id"], {"count": len(files)})
    return {"ok": True, "count": len(files)}


@router.post("/{did}/attachments", status_code=201)
async def add_attachments(did: str, request: Request, ctx: Ctx = Depends(need("debts.edit", "debts.create"))):
    _, files = await read_body(request)
    return await run_in_threadpool(_add_attachments, ctx, did, files)


@router.get("/{did}/attachments/{aid}")
def get_attachment(did: str, aid: str, ctx: Ctx = Depends(need("debts.view"))):
    a = q1("SELECT * FROM debt_attachments WHERE id=%s AND debt_id=%s AND business_id=%s", (aid, did, ctx.business_id)) if is_uuid(aid) and is_uuid(did) else None
    if not a:
        raise not_found("File not found")
    from urllib.parse import quote
    return Response(storage.read_file(a["file_path"]), media_type=a["mime_type"],
                    headers={"Content-Disposition": f"inline; filename=\"{quote(a['original_name'])}\"", "X-Content-Type-Options": "nosniff"})
