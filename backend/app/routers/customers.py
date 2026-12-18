from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import config, storage
from ..audit import audit_ctx
from ..db import q, q1, tx
from ..debt_service import sync_statuses
from ..errors import bad_request, not_found
from ..schemas import OptEmail, Phone, S
from ..security import Ctx, need
from ..util import read_body
from .auth import new_invite_token

router = APIRouter(prefix="/api/customers", tags=["customers"])


class CustomerIn(BaseModel):
    fullName: S(2, 120)
    phone: Phone
    email: OptEmail = None
    address: Optional[S(0, 400)] = None
    notes: Optional[S(0, 2000)] = None
    status: Optional[Literal["active", "inactive", "blocked"]] = None


class CustomerPatch(BaseModel):
    fullName: Optional[S(2, 120)] = None
    phone: Optional[Phone] = None
    email: OptEmail = None
    address: Optional[S(0, 400)] = None
    notes: Optional[S(0, 2000)] = None
    status: Optional[Literal["active", "inactive", "blocked"]] = None


SUMMARY_SQL = """
  c.id, c.full_name, c.phone, c.email, c.address, c.notes, c.status, c.created_at, c.user_id IS NOT NULL AS has_portal,
  (c.photo_path IS NOT NULL) AS has_photo, c.photo_consent,
  COALESCE(t.outstanding,0)::float AS outstanding, COALESCE(t.repaid,0)::float AS total_repaid, COALESCE(t.active_debts,0)::int AS active_debts"""
SUMMARY_JOIN = """
  LEFT JOIN (SELECT d.customer_id,
      sum(CASE WHEN d.status IN ('unpaid','partially_paid','overdue') THEN b.balance ELSE 0 END) AS outstanding,
      sum(b.confirmed_paid) AS repaid,
      count(*) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue')) AS active_debts
    FROM debts d JOIN debt_balances b ON b.debt_id=d.id WHERE d.business_id=%(bid)s GROUP BY d.customer_id) t ON t.customer_id=c.id"""


class ListQ(BaseModel):
    search: Optional[S(0, 100)] = None
    status: Optional[Literal["active", "inactive", "blocked"]] = None
    sort: Literal["name", "outstanding", "created"] = "name"
    dir: Literal["asc", "desc"] = "asc"
    page: int = 1
    pageSize: int = 20
    hasBalance: Optional[Literal["true", "false"]] = None


def _bounded(f):
    from ..errors import HttpError
    if f.page < 1 or not 1 <= f.pageSize <= 100:
        raise HttpError(422, "Validation failed", "validation", [{"path": "page", "message": "Invalid pagination"}])


@router.get("")
def list_customers(f: Annotated[ListQ, Query()], ctx: Ctx = Depends(need("customers.view"))):
    _bounded(f)
    sync_statuses(business_id=ctx.business_id)
    where = ["c.business_id=%(bid)s"]
    p = {"bid": ctx.business_id}
    if f.search:
        p["s"] = f"%{f.search}%"
        where.append("(c.full_name ILIKE %(s)s OR c.phone ILIKE %(s)s OR c.email ILIKE %(s)s)")
    if f.status:
        p["st"] = f.status
        where.append("c.status=%(st)s")
    if f.hasBalance == "true":
        where.append("COALESCE(t.outstanding,0) > 0")
    order = {"name": "c.full_name", "outstanding": "COALESCE(t.outstanding,0)", "created": "c.created_at"}[f.sort]
    w = " AND ".join(where)
    total = q1(f"SELECT count(*)::int n FROM customers c {SUMMARY_JOIN} WHERE {w}", p)
    rows = q(f"SELECT {SUMMARY_SQL} FROM customers c {SUMMARY_JOIN} WHERE {w} ORDER BY {order} {'DESC' if f.dir == 'desc' else 'ASC'}, c.id "
             f"LIMIT {f.pageSize} OFFSET {(f.page - 1) * f.pageSize}", p)
    return {"items": rows, "total": total["n"], "page": f.page, "pageSize": f.pageSize}


@router.post("", status_code=201)
def create_customer(b: CustomerIn, ctx: Ctx = Depends(need("customers.create"))):
    with tx() as c:
        r = q1("INSERT INTO customers(business_id,full_name,phone,email,address,notes,status,created_by) VALUES(%s,%s,%s,%s,%s,%s,COALESCE(%s,'active'),%s) RETURNING *",
               (ctx.business_id, b.fullName, b.phone, b.email, b.address, b.notes, b.status, ctx.user.id), c)
        audit_ctx(c, ctx, "customer.created", "customer", r["id"], {"name": b.fullName})
    return r


def load_customer(business_id: str, cid: str) -> dict:
    try:
        c = q1(f"SELECT {SUMMARY_SQL} FROM customers c {SUMMARY_JOIN} WHERE c.id=%(id)s AND c.business_id=%(bid)s", {"bid": business_id, "id": cid})
    except Exception:  # malformed id
        c = None
    if not c:
        raise not_found("Customer not found")
    return c


@router.get("/{cid}")
def get_customer(cid: str, ctx: Ctx = Depends(need("customers.view"))):
    sync_statuses(business_id=ctx.business_id)
    c = load_customer(ctx.business_id, cid)
    debts = q("""SELECT d.id,d.reference,d.description,d.original_amount::float,d.transaction_date,d.due_date,d.status,b.balance::float,b.confirmed_paid::float,cat.name AS category
                 FROM debts d JOIN debt_balances b ON b.debt_id=d.id LEFT JOIN debt_categories cat ON cat.id=d.category_id
                 WHERE d.customer_id=%s AND d.business_id=%s ORDER BY d.transaction_date DESC, d.created_at DESC""", (cid, ctx.business_id))
    payments = q("""SELECT p.id,p.reference,p.amount::float,p.payment_date,p.method,p.status,d.reference AS debt_reference,d.id AS debt_id
                    FROM payments p JOIN debts d ON d.id=p.debt_id WHERE p.customer_id=%s AND p.business_id=%s ORDER BY p.payment_date DESC, p.created_at DESC LIMIT 100""",
                 (cid, ctx.business_id))
    return {**c, "debts": debts, "payments": payments}


@router.patch("/{cid}")
def update_customer(cid: str, b: CustomerPatch, ctx: Ctx = Depends(need("customers.edit"))):
    before = load_customer(ctx.business_id, cid)
    changes = b.model_dump(exclude_none=True)
    with tx() as c:
        q("""UPDATE customers SET full_name=COALESCE(%s,full_name), phone=COALESCE(%s,phone), email=COALESCE(%s,email), address=COALESCE(%s,address),
             notes=COALESCE(%s,notes), status=COALESCE(%s,status), updated_at=now() WHERE id=%s AND business_id=%s""",
          (b.fullName, b.phone, b.email, b.address, b.notes, b.status, cid, ctx.business_id), c)
        audit_ctx(c, ctx, "customer.updated", "customer", cid, {"before": {"name": before["full_name"], "phone": before["phone"], "status": before["status"]}, "changes": changes})
    return load_customer(ctx.business_id, cid)


# Photo: optional, needs an explicit consent flag, stored privately and served only through this authorised route.
def _put_photo(ctx: Ctx, cid: str, fields: dict, files: list):
    load_customer(ctx.business_id, cid)
    if fields.get("consent") != "true":
        raise bad_request("Customer consent is required to store a photograph")
    photo = next((f for f in files if f[0] == "photo"), None)
    if not photo:
        raise bad_request("No photo uploaded")
    _, name, mime, data = photo
    if not mime.startswith("image/"):
        raise bad_request("Photo must be an image")
    rel = storage.save_file(ctx.business_id, "customers", name, mime, data)
    old = q1("SELECT photo_path FROM customers WHERE id=%s", (cid,))
    q("UPDATE customers SET photo_path=%s, photo_consent=true, updated_at=now() WHERE id=%s AND business_id=%s", (rel, cid, ctx.business_id))
    storage.delete_file(old and old["photo_path"])
    with tx() as c:
        audit_ctx(c, ctx, "customer.photo_updated", "customer", cid)
    return {"ok": True}


@router.put("/{cid}/photo")
async def put_photo(cid: str, request: Request, ctx: Ctx = Depends(need("customers.edit"))):
    fields, files = await read_body(request)
    return await run_in_threadpool(_put_photo, ctx, cid, fields, files)


@router.delete("/{cid}/photo")
def delete_photo(cid: str, ctx: Ctx = Depends(need("customers.edit"))):
    old = q1("SELECT photo_path FROM customers WHERE id=%s AND business_id=%s", (cid, ctx.business_id)) if _uuid(cid) else None
    if not old:
        raise not_found("Customer not found")
    storage.delete_file(old["photo_path"])
    q("UPDATE customers SET photo_path=NULL, photo_consent=false WHERE id=%s AND business_id=%s", (cid, ctx.business_id))
    with tx() as c:
        audit_ctx(c, ctx, "customer.photo_removed", "customer", cid)
    return {"ok": True}


def _uuid(s):
    from ..security import is_uuid
    return is_uuid(s)


@router.get("/{cid}/photo")
def get_photo(cid: str, ctx: Ctx = Depends(need("customers.view"))):
    c = q1("SELECT photo_path FROM customers WHERE id=%s AND business_id=%s", (cid, ctx.business_id)) if _uuid(cid) else None
    if not c or not c["photo_path"]:
        raise not_found("No photo")
    data = storage.read_file(c["photo_path"])
    mime = "image/png" if data[:4] == b"\x89PNG" else "image/webp" if data[:4] == b"RIFF" else "image/jpeg"
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


class InviteIn(BaseModel):
    email: OptEmail = None


# Portal invitation. The link is returned to the owner/staff to share; email delivery is NOT implemented (needs a provider).
@router.post("/{cid}/invite", status_code=201)
def invite(cid: str, b: InviteIn, ctx: Ctx = Depends(need("customers.edit"))):
    c = q1("SELECT * FROM customers WHERE id=%s AND business_id=%s", (cid, ctx.business_id)) if _uuid(cid) else None
    if not c:
        raise not_found("Customer not found")
    if c["user_id"]:
        raise bad_request("This customer already has portal access")
    email = b.email or c["email"]
    if not email:
        raise bad_request("An email address is needed to invite the customer")
    token, h = new_invite_token()
    with tx() as cl:
        q("DELETE FROM customer_invitations WHERE customer_id=%s AND accepted_at IS NULL", (c["id"],), cl)
        q("INSERT INTO customer_invitations(business_id,customer_id,email,token_hash,expires_at,created_by) VALUES(%s,%s,%s,%s,now()+interval '7 days',%s)",
          (ctx.business_id, c["id"], email, h, ctx.user.id), cl)
        audit_ctx(cl, ctx, "customer.invited", "customer", c["id"], {"email": email})
    return {"inviteUrl": f"{config.APP_URL}/invite/{token}", "expiresInDays": 7, "emailSent": False}
