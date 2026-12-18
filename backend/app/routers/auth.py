import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional
import base64
import hmac
import struct
import time
import jwt
from cryptography.fernet import Fernet

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ..audit import audit
from ..db import q, q1, tx
from ..errors import HttpError, bad_request
from ..schemas import Email, Password, Phone, S
from .. import config
from ..security import User, burn_time, check_password, clear_auth_cookie, get_user, hash_password, set_auth_cookie, sign_token, Ctx, owner_only

router = APIRouter(prefix="/api/auth", tags=["auth"])

DEFAULT_CATEGORIES = ["Credit sale", "Service debt", "Personal loan", "Business loan", "Instalment transaction", "Other"]


def contexts(user_id: str) -> dict:
    businesses = q("""SELECT b.id, b.name, b.currency, m.role, m.permissions FROM memberships m JOIN businesses b ON b.id=m.business_id
                      WHERE m.user_id=%s AND m.status='active' AND b.status='active' ORDER BY b.name""", (user_id,))
    customer_accounts = q("""SELECT c.id AS customer_id, c.full_name, b.id AS business_id, b.name AS business_name, b.currency FROM customers c
                             JOIN businesses b ON b.id=c.business_id WHERE c.user_id=%s AND c.status<>'blocked' AND b.status='active'""", (user_id,))
    return {"businesses": businesses, "customerAccounts": customer_accounts}


def session(resp: Response, user: dict) -> dict:
    set_auth_cookie(resp, sign_token(str(user["id"])))
    return {"user": {"id": user["id"], "email": user["email"], "fullName": user["full_name"], "isPlatformAdmin": user["is_platform_admin"]}, **contexts(user["id"])}


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(config.JWT_SECRET.encode()).digest())
    return Fernet(key)


def _base32_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _totp(secret: str, timestamp: int | None = None) -> str:
    raw = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int((timestamp if timestamp is not None else time.time()) // 30)
    digest = hmac.new(raw, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0f
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff) % 1000000
    return f"{code:06d}"


def _verify_totp(secret: str, code: str) -> bool:
    now = int(time.time())
    return any(hmac.compare_digest(_totp(secret, now + delta * 30), code) for delta in (-1, 0, 1))


def _challenge(user: dict) -> str:
    return jwt.encode({"sub": str(user["id"]), "purpose": "2fa", "exp": int(time.time()) + 300}, config.JWT_SECRET, algorithm="HS256")


class RegisterIn(BaseModel):
    fullName: S(2, 120)
    email: Email
    password: Password
    phone: Optional[S(0, 30)] = None
    businessName: S(2, 160)
    businessType: S(0, 60) = "general"
    currency: str = Field("MYR", min_length=3, max_length=3)


@router.post("/register", status_code=201)
def register(b: RegisterIn, request: Request, response: Response):
    pw = hash_password(b.password)
    with tx() as c:
        if q1("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (b.email,), c):
            raise HttpError(409, "An account with this email already exists", "duplicate")
        u = q1("INSERT INTO users(email,password_hash,full_name,phone) VALUES(%s,%s,%s,%s) RETURNING *", (b.email, pw, b.fullName, b.phone or None), c)
        biz = q1("INSERT INTO businesses(name,business_type,currency,phone,email) VALUES(%s,%s,%s,%s,%s) RETURNING id",
                 (b.businessName, b.businessType, b.currency.upper(), b.phone or None, b.email), c)
        q("INSERT INTO memberships(business_id,user_id,role) VALUES(%s,%s,'owner')", (biz["id"], u["id"]), c)
        q("INSERT INTO business_settings(business_id) VALUES(%s)", (biz["id"],), c)
        for name in DEFAULT_CATEGORIES:
            q("INSERT INTO debt_categories(business_id,name) VALUES(%s,%s)", (biz["id"], name), c)
        audit(c, business_id=biz["id"], user_id=u["id"], actor=u["full_name"], action="business.registered", entity_type="business", entity_id=biz["id"], ip=_ip(request))
    return session(response, u)


class LoginIn(BaseModel):
    email: Email
    password: S(1, 128)


@router.post("/login")
def login(b: LoginIn, response: Response):
    user = q1("SELECT * FROM users WHERE lower(email)=lower(%s)", (b.email,))
    generic = HttpError(401, "Incorrect email or password", "invalid_credentials")
    if not user:
        burn_time()
        raise generic
    if user["locked_until"] and user["locked_until"] > datetime.now(timezone.utc):
        raise HttpError(429, "Too many failed attempts. Try again in a few minutes.", "locked")
    if user["status"] != "active":
        raise HttpError(403, "This account is disabled", "disabled")
    if not check_password(b.password, user["password_hash"]):
        n = user["failed_logins"] + 1  # 5th consecutive failure locks the account for 15 minutes and resets the counter
        q("""UPDATE users SET failed_logins=CASE WHEN %(n)s::int>=5 THEN 0 ELSE %(n)s::int END,
             locked_until=CASE WHEN %(n)s::int>=5 THEN now()+interval '15 minutes' ELSE NULL END WHERE id=%(id)s""", {"n": n, "id": user["id"]})
        raise generic
    q("UPDATE users SET failed_logins=0, locked_until=NULL WHERE id=%s", (user["id"],))
    if user["totp_enabled"]:
        return {"requires2fa": True, "challenge": _challenge(user)}
    required = q1("""SELECT 1 FROM memberships m JOIN business_settings s ON s.business_id=m.business_id
                     WHERE m.user_id=%s AND m.role='owner' AND m.status='active' AND s.require_2fa=true LIMIT 1""", (user["id"],))
    if required:
        raise HttpError(403, "Two-factor authentication setup is required for this account", "2fa_required")
    return session(response, user)


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookie(response)
    return {"ok": True}


class TotpCodeIn(BaseModel):
    code: S(6, 20)


@router.post("/2fa/setup")
def setup_2fa(ctx: Ctx = Depends(owner_only)):
    secret = _base32_secret()
    encrypted = _fernet().encrypt(secret.encode()).decode()
    recovery = [secrets.token_hex(5) for _ in range(10)]
    hashes = [hashlib.sha256(code.encode()).hexdigest() for code in recovery]
    q("""UPDATE users SET totp_secret_encrypted=%s,recovery_codes_hashes=%s,totp_enabled=false
         WHERE id=%s""", (encrypted, hashes, ctx.user.id))
    issuer = "LDTS"
    uri = f"otpauth://totp/{issuer}:{ctx.user.email}?secret={secret}&issuer={issuer}&digits=6&period=30"
    return {"otpauthUri": uri, "recoveryCodes": recovery}


class Enable2faIn(BaseModel):
    code: S(6, 20)


@router.post("/2fa/enable")
def enable_2fa(b: Enable2faIn, ctx: Ctx = Depends(owner_only)):
    row = q1("SELECT totp_secret_encrypted FROM users WHERE id=%s", (ctx.user.id,))
    if not row or not row["totp_secret_encrypted"]:
        raise bad_request("Set up two-factor authentication first")
    secret = _fernet().decrypt(row["totp_secret_encrypted"].encode()).decode()
    if not _verify_totp(secret, b.code):
        raise bad_request("Invalid authenticator code")
    q("UPDATE users SET totp_enabled=true,token_version=token_version+1 WHERE id=%s", (ctx.user.id,))
    return {"ok": True}


class Verify2faIn(BaseModel):
    challenge: S(32, 1000)
    code: S(6, 20)


@router.post("/2fa/verify")
def verify_2fa(b: Verify2faIn, response: Response):
    try:
        payload = jwt.decode(b.challenge, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HttpError(401, "The two-factor challenge has expired", "invalid_challenge")
    if payload.get("purpose") != "2fa" or not payload.get("sub"):
        raise HttpError(401, "The two-factor challenge is invalid", "invalid_challenge")
    user = q1("SELECT * FROM users WHERE id=%s AND status='active' AND totp_enabled=true", (payload["sub"],))
    if not user or not user["totp_secret_encrypted"]:
        raise HttpError(401, "Two-factor authentication is unavailable", "invalid_challenge")
    secret = _fernet().decrypt(user["totp_secret_encrypted"].encode()).decode()
    if _verify_totp(secret, b.code):
        return session(response, user)
    digest = hashlib.sha256(b.code.encode()).hexdigest()
    if digest in (user["recovery_codes_hashes"] or []):
        remaining = [x for x in user["recovery_codes_hashes"] if x != digest]
        q("UPDATE users SET recovery_codes_hashes=%s,token_version=token_version+1 WHERE id=%s", (remaining, user["id"]))
        return session(response, q1("SELECT * FROM users WHERE id=%s", (user["id"],)))
    raise bad_request("Invalid authenticator or recovery code")


@router.get("/me")
def me(user: User = Depends(get_user)):
    return {"user": {"id": user.id, "email": user.email, "fullName": user.full_name, "isPlatformAdmin": user.is_platform_admin}, **contexts(user.id)}


class ChangePwIn(BaseModel):
    currentPassword: S(1, 128)
    newPassword: Password


@router.post("/change-password")
def change_password(b: ChangePwIn, user: User = Depends(get_user)):
    u = q1("SELECT password_hash FROM users WHERE id=%s", (user.id,))
    if not check_password(b.currentPassword, u["password_hash"]):
        raise bad_request("Current password is incorrect")
    q("UPDATE users SET password_hash=%s, token_version=token_version+1 WHERE id=%s", (hash_password(b.newPassword), user.id))
    return {"ok": True}


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: S(32, 200)
    newPassword: Password


@router.post("/forgot-password")
def forgot_password(b: ForgotPasswordIn, request: Request):
    user = q1("SELECT id,email,status FROM users WHERE lower(email)=lower(%s)", (b.email,))
    if user and user["status"] == "active":
        import secrets
        token = secrets.token_urlsafe(32)
        digest = hash_token(token)
        with tx() as c:
            q("UPDATE password_reset_tokens SET used_at=now() WHERE user_id=%s AND used_at IS NULL", (user["id"],), c)
            q("INSERT INTO password_reset_tokens(user_id,token_hash,expires_at) VALUES(%s,%s,now()+interval '30 minutes')",
              (user["id"], digest), c)
            audit(c, user_id=user["id"], actor=user["email"], action="password.reset_requested",
                  entity_type="user", entity_id=user["id"], details={"delivery": "provider_not_configured"}, ip=_ip(request))
    return {"ok": True, "message": "If an account exists for that email, password reset instructions will be delivered when email credentials are configured."}


@router.post("/reset-password")
def reset_password(b: ResetPasswordIn, request: Request, response: Response):
    digest = hash_token(b.token)
    with tx() as c:
        row = q1("""SELECT t.id,t.user_id,u.status FROM password_reset_tokens t
                    JOIN users u ON u.id=t.user_id
                    WHERE t.token_hash=%s AND t.used_at IS NULL AND t.expires_at>now()
                    FOR UPDATE""", (digest,), c)
        if not row or row["status"] != "active":
            raise HttpError(400, "This password reset link is invalid or has expired", "invalid_reset_token")
        q("UPDATE password_reset_tokens SET used_at=now() WHERE id=%s", (row["id"],), c)
        q("UPDATE password_reset_tokens SET used_at=now() WHERE user_id=%s AND used_at IS NULL", (row["user_id"],), c)
        q("UPDATE users SET password_hash=%s,token_version=token_version+1,failed_logins=0,locked_until=NULL WHERE id=%s",
          (hash_password(b.newPassword), row["user_id"]), c)
        audit(c, user_id=row["user_id"], action="password.reset_completed",
              entity_type="user", entity_id=row["user_id"], ip=_ip(request))
    clear_auth_cookie(response)
    return {"ok": True, "message": "Password updated. Sign in again."}


@router.post("/logout-everywhere")
def logout_everywhere(user: User = Depends(get_user)):
    q("UPDATE users SET token_version=token_version+1 WHERE id=%s", (user.id,))
    return {"ok": True}


# ---- Customer invitation acceptance (public; the token is the credential, only its hash is stored) ----
def hash_token(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def new_invite_token() -> tuple[str, str]:
    t = secrets.token_hex(32)
    return t, hash_token(t)


def _expired(inv) -> bool:
    return (not inv) or inv["accepted_at"] is not None or inv["expires_at"] < datetime.now(timezone.utc)


@router.get("/invitations/{token}")
def get_invitation(token: str):
    inv = q1("""SELECT i.email, i.expires_at, i.accepted_at, c.full_name, b.name AS business_name FROM customer_invitations i
                JOIN customers c ON c.id=i.customer_id JOIN businesses b ON b.id=i.business_id WHERE i.token_hash=%s""", (hash_token(token),))
    if _expired(inv):
        raise HttpError(404, "This invitation is invalid or has expired", "not_found")
    return {"email": inv["email"], "customerName": inv["full_name"], "businessName": inv["business_name"]}


class AcceptIn(BaseModel):
    password: Optional[Password] = None
    fullName: Optional[S(2, 120)] = None


@router.post("/invitations/{token}/accept")
def accept_invitation(token: str, b: AcceptIn, request: Request, response: Response):
    with tx() as c:
        inv = q1("SELECT * FROM customer_invitations WHERE token_hash=%s FOR UPDATE", (hash_token(token),), c)
        if _expired(inv):
            raise HttpError(404, "This invitation is invalid or has expired", "not_found")
        cust = q1("SELECT * FROM customers WHERE id=%s AND business_id=%s FOR UPDATE", (inv["customer_id"], inv["business_id"]), c)
        if not cust or cust["user_id"]:
            raise HttpError(409, "This customer already has portal access", "conflict")
        u = q1("SELECT * FROM users WHERE lower(email)=lower(%s)", (inv["email"],), c)
        if u:  # existing account: the invitee must prove ownership with that account's password
            if not b.password or not check_password(b.password, u["password_hash"]):
                raise HttpError(401, "Enter the password of your existing account to link it", "invalid_credentials")
        else:
            if not b.password:
                raise bad_request("Choose a password")
            u = q1("INSERT INTO users(email,password_hash,full_name,phone) VALUES(%s,%s,%s,%s) RETURNING *",
                   (inv["email"], hash_password(b.password), b.fullName or cust["full_name"], cust["phone"]), c)
        q("UPDATE customers SET user_id=%s, updated_at=now() WHERE id=%s", (u["id"], cust["id"]), c)
        q("UPDATE customer_invitations SET accepted_at=now() WHERE id=%s", (inv["id"],), c)
        audit(c, business_id=inv["business_id"], user_id=u["id"], actor=u["full_name"], action="customer.portal_activated", entity_type="customer", entity_id=cust["id"], ip=_ip(request))
    return session(response, u)
