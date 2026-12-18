from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ..audit import audit, audit_ctx
from ..db import q, q1, tx
from ..debt_service import generate_reminders, sync_statuses
from ..errors import HttpError, bad_request, conflict, not_found
from ..permissions import DEFAULT_STAFF_PERMISSIONS, PERMISSIONS
from ..schemas import Email, Password, S, validate
from ..security import Ctx, User, get_ctx, hash_password, is_uuid, need, owner_only, platform_admin

notifications_router = APIRouter(prefix="/api/notifications", tags=["notifications"])
staff_router = APIRouter(prefix="/api/staff", tags=["staff"])
settings_router = APIRouter(prefix="/api/settings", tags=["settings"])
audit_router = APIRouter(prefix="/api/audit", tags=["audit"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


def _page(qp: dict, default_size: int) -> tuple[int, int]:
    try:
        page, size = int(qp.get("page", 1)), int(qp.get("pageSize", default_size))
    except ValueError:
        raise HttpError(422, "Validation failed", "validation", [{"path": "page", "message": "Must be a number"}])
    if page < 1 or not 1 <= size <= 100:
        raise HttpError(422, "Validation failed", "validation", [{"path": "pageSize", "message": "Invalid pagination"}])
    return page, size


# ---------------- notifications (staff side) ----------------
# Business-wide notifications (user_id NULL) are shared; read state is tracked per user in notification_reads.
@notifications_router.get("")
def list_notifications(request: Request, ctx: Ctx = Depends(get_ctx)):
    qp = dict(request.query_params)
    page, size = _page(qp, 30)
    if qp.get("unread") not in (None, "true", "false"):
        raise HttpError(422, "Validation failed", "validation", [{"path": "unread", "message": "Invalid value"}])
    sync_statuses(business_id=ctx.business_id)
    generate_reminders(ctx.business_id)
    base = """FROM notifications n LEFT JOIN notification_reads r ON r.notification_id=n.id AND r.user_id=%(u)s
              WHERE n.business_id=%(b)s AND n.customer_id IS NULL AND (n.user_id IS NULL OR n.user_id=%(u)s)"""
    cond = " AND r.read_at IS NULL" if qp.get("unread") == "true" else ""
    p = {"b": ctx.business_id, "u": ctx.user.id}
    items = q(f"SELECT n.id,n.type,n.title,n.body,n.link,n.created_at,(r.read_at IS NOT NULL) AS read {base}{cond} ORDER BY n.created_at DESC LIMIT {size} OFFSET {(page - 1) * size}", p)
    unread = q1(f"SELECT count(*)::int n {base} AND r.read_at IS NULL", p)
    return {"items": items, "unread": unread["n"]}


@notifications_router.post("/read-all")
def read_all(ctx: Ctx = Depends(get_ctx)):
    q("""INSERT INTO notification_reads(notification_id,user_id) SELECT n.id,%(u)s FROM notifications n
         WHERE n.business_id=%(b)s AND n.customer_id IS NULL AND (n.user_id IS NULL OR n.user_id=%(u)s) ON CONFLICT DO NOTHING""", {"b": ctx.business_id, "u": ctx.user.id})
    return {"ok": True}


@notifications_router.post("/{nid}/read")
def read_one(nid: str, ctx: Ctx = Depends(get_ctx)):
    n = q1("SELECT id FROM notifications WHERE id=%s AND business_id=%s AND customer_id IS NULL", (nid, ctx.business_id)) if is_uuid(nid) else None
    if not n:
        raise not_found("Notification not found")
    q("INSERT INTO notification_reads(notification_id,user_id) VALUES(%s,%s) ON CONFLICT DO NOTHING", (n["id"], ctx.user.id))
    return {"ok": True}


# ---------------- staff (owner only) ----------------
Perm = Literal[tuple(PERMISSIONS)]  # type: ignore[valid-type]


class StaffIn(BaseModel):
    fullName: S(2, 120)
    email: Email
    password: Password
    phone: Optional[S(0, 30)] = None
    permissions: list[Perm] = Field(default_factory=lambda: list(DEFAULT_STAFF_PERMISSIONS), max_length=len(PERMISSIONS))


class StaffPatch(BaseModel):
    permissions: Optional[list[Perm]] = Field(None, max_length=len(PERMISSIONS))
    status: Optional[Literal["active", "disabled"]] = None


@staff_router.get("")
def list_staff(ctx: Ctx = Depends(owner_only)):
    rows = q("""SELECT m.id AS membership_id, u.id AS user_id, u.full_name, u.email, u.phone, m.role, m.permissions, m.status, m.created_at
                FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.business_id=%s ORDER BY m.role, u.full_name""", (ctx.business_id,))
    return {"items": rows, "availablePermissions": list(PERMISSIONS)}


@staff_router.post("", status_code=201)
def create_staff(b: StaffIn, ctx: Ctx = Depends(owner_only)):
    pw = hash_password(b.password)
    with tx() as c:
        if q1("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (b.email,), c):
            raise conflict("An account with this email already exists. Ask the person to use a different email.")
        u = q1("INSERT INTO users(email,password_hash,full_name,phone) VALUES(%s,%s,%s,%s) RETURNING id,full_name,email", (b.email, pw, b.fullName, b.phone or None), c)
        q("INSERT INTO memberships(business_id,user_id,role,permissions) VALUES(%s,%s,'staff',%s)", (ctx.business_id, u["id"], list(b.permissions)), c)
        audit_ctx(c, ctx, "staff.created", "user", u["id"], {"name": b.fullName, "email": b.email, "permissions": list(b.permissions)})
    return u


@staff_router.patch("/{user_id}")
def patch_staff(user_id: str, b: StaffPatch, ctx: Ctx = Depends(owner_only)):
    m = q1("SELECT * FROM memberships WHERE business_id=%s AND user_id=%s", (ctx.business_id, user_id)) if is_uuid(user_id) else None
    if not m:
        raise not_found("Staff member not found")
    if m["role"] == "owner":
        raise bad_request("The owner account cannot be changed here")
    with tx() as c:
        q("UPDATE memberships SET permissions=COALESCE(%s,permissions), status=COALESCE(%s,status) WHERE id=%s AND business_id=%s",
          (list(b.permissions) if b.permissions is not None else None, b.status, m["id"], ctx.business_id), c)
        audit_ctx(c, ctx, "staff.permissions_changed" if b.permissions is not None else "staff.status_changed", "user", m["user_id"],
                  {"before": {"permissions": m["permissions"], "status": m["status"]}, "after": b.model_dump(exclude_none=True)})
    return {"ok": True}


# ---------------- settings ----------------
class BusinessPatch(BaseModel):
    name: Optional[S(2, 160)] = None
    businessType: Optional[S(0, 60)] = None
    phone: Optional[S(0, 30)] = None
    email: Optional[str] = None
    address: Optional[S(0, 400)] = None


class SettingsPatch(BaseModel):
    paymentMethods: Optional[list[Annotated[str, Field(pattern=r"^[a-z0-9_]{2,30}$")]]] = Field(None, min_length=1, max_length=12)
    staffPaymentsNeedConfirmation: Optional[bool] = None
    allowCustomerPaymentSubmission: Optional[bool] = None
    allowAdjustments: Optional[bool] = None
    reminderDaysBefore: Optional[int] = Field(None, ge=0, le=60)
    referencePrefix: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{1,8}$")
    require2fa: Optional[bool] = None
    requireEmailVerification: Optional[bool] = None


class SettingsIn(BaseModel):
    business: Optional[BusinessPatch] = None
    settings: Optional[SettingsPatch] = None


@settings_router.get("")
def get_settings(ctx: Ctx = Depends(get_ctx)):
    biz = q1("SELECT id,name,business_type,phone,email,address,currency FROM businesses WHERE id=%s", (ctx.business_id,))
    s = q1("""SELECT payment_methods,staff_payments_need_confirmation,allow_customer_payment_submission,allow_adjustments,reminder_days_before,reference_prefix,external_channels,require_2fa,require_email_verification
              FROM business_settings WHERE business_id=%s""", (ctx.business_id,))
    return {"business": biz, "settings": s}


@settings_router.patch("")
def patch_settings(b: SettingsIn, ctx: Ctx = Depends(owner_only)):
    if b.business and b.business.email not in (None, "") and "@" not in b.business.email:
        raise HttpError(422, "Validation failed", "validation", [{"path": "business.email", "message": "Invalid email address"}])
    with tx() as c:
        x = b.business
        if x:
            q("""UPDATE businesses SET name=COALESCE(%s,name),business_type=COALESCE(%s,business_type),phone=COALESCE(%s,phone),email=COALESCE(%s,email),address=COALESCE(%s,address) WHERE id=%s""",
              (x.name, x.businessType, x.phone, x.email, x.address, ctx.business_id), c)
        s = b.settings
        if s:
            q("""UPDATE business_settings SET payment_methods=COALESCE(%s,payment_methods), staff_payments_need_confirmation=COALESCE(%s,staff_payments_need_confirmation),
                 allow_customer_payment_submission=COALESCE(%s,allow_customer_payment_submission), allow_adjustments=COALESCE(%s,allow_adjustments),
                 reminder_days_before=COALESCE(%s,reminder_days_before), reference_prefix=COALESCE(%s,reference_prefix),
                 require_2fa=COALESCE(%s,require_2fa), require_email_verification=COALESCE(%s,require_email_verification),
                 updated_at=now() WHERE business_id=%s""",
              (s.paymentMethods, s.staffPaymentsNeedConfirmation, s.allowCustomerPaymentSubmission, s.allowAdjustments, s.reminderDaysBefore,
               s.referencePrefix, s.require2fa, s.requireEmailVerification, ctx.business_id), c)
        audit_ctx(c, ctx, "settings.updated", "business", ctx.business_id, b.model_dump(exclude_none=True))
    return {"ok": True}


# ---------------- audit log (read-only; the table rejects UPDATE/DELETE) ----------------
@audit_router.get("")
def list_audit(request: Request, ctx: Ctx = Depends(need("audit.view"))):
    qp = dict(request.query_params)
    page, size = _page(qp, 30)
    if qp.get("userId") and not is_uuid(qp["userId"]):
        raise HttpError(422, "Validation failed", "validation", [{"path": "userId", "message": "Invalid id"}])
    where, p = ["a.business_id=%(b)s"], {"b": ctx.business_id}
    if qp.get("entityType"):
        p["et"] = qp["entityType"][:40]
        where.append("a.entity_type=%(et)s")
    if qp.get("action"):
        p["ac"] = qp["action"][:60] + "%"
        where.append("a.action LIKE %(ac)s")
    if qp.get("userId"):
        p["u"] = qp["userId"]
        where.append("a.user_id=%(u)s")
    w = " AND ".join(where)
    total = q1(f"SELECT count(*)::int n FROM audit_logs a WHERE {w}", p)
    items = q(f"""SELECT a.id,a.action,a.entity_type,a.entity_id,a.details,a.created_at,COALESCE(a.actor_label,'System') AS actor FROM audit_logs a
                  WHERE {w} ORDER BY a.id DESC LIMIT {size} OFFSET {(page - 1) * size}""", p)
    return {"items": items, "total": total["n"], "page": page, "pageSize": size}


# ---------------- platform administration (no access to business financial data) ----------------
@admin_router.get("/stats")
def admin_stats(_: User = Depends(platform_admin)):
    return q1("""SELECT (SELECT count(*)::int FROM businesses) AS businesses, (SELECT count(*)::int FROM businesses WHERE status='active') AS active_businesses,
                 (SELECT count(*)::int FROM users) AS users, (SELECT count(*)::int FROM customers) AS customers""")


@admin_router.get("/businesses")
def admin_businesses(_: User = Depends(platform_admin)):
    # Counts and account metadata only: never balances, customer names or transactions.
    return q("""SELECT b.id,b.name,b.business_type,b.status,b.created_at,
                (SELECT count(*)::int FROM memberships m WHERE m.business_id=b.id) AS users, (SELECT count(*)::int FROM customers c WHERE c.business_id=b.id) AS customers,
                (SELECT u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.business_id=b.id AND m.role='owner' LIMIT 1) AS owner_email
                FROM businesses b ORDER BY b.created_at DESC""")


class BizStatus(BaseModel):
    status: Literal["active", "suspended"]


@admin_router.patch("/businesses/{bid}")
def admin_business_status(bid: str, b: BizStatus, user: User = Depends(platform_admin)):
    r = q1("UPDATE businesses SET status=%s WHERE id=%s RETURNING id,status", (b.status, bid)) if is_uuid(bid) else None
    if not r:
        raise not_found("Business not found")
    with tx() as c:
        audit(c, business_id=r["id"], user_id=user.id, actor=f"{user.full_name} (platform admin)", action=f"business.{b.status}", entity_type="business", entity_id=r["id"], ip=user.ip)
    return r


@admin_router.get("/users")
def admin_users(_: User = Depends(platform_admin)):
    return q("SELECT id,email,full_name,status,is_platform_admin,created_at FROM users ORDER BY created_at DESC LIMIT 200")


class UserStatus(BaseModel):
    status: Literal["active", "disabled"]


@admin_router.patch("/users/{uid}")
def admin_user_status(uid: str, b: UserStatus, user: User = Depends(platform_admin)):
    if uid == user.id:
        raise bad_request("You cannot disable your own account")
    r = q1("UPDATE users SET status=%s WHERE id=%s RETURNING id,status", (b.status, uid)) if is_uuid(uid) else None
    if not r:
        raise not_found("User not found")
    with tx() as c:
        audit(c, business_id=None, user_id=user.id, actor=user.full_name, action=f"user.{b.status}", entity_type="user", entity_id=r["id"], ip=user.ip)
    return r
