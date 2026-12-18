"""Authentication (JWT in httpOnly cookie or Bearer) and per-request authorisation (membership + permissions read from DB)."""
import re
import time
from dataclasses import dataclass, field

import bcrypt
import jwt
from fastapi import Depends, Request, Response

from . import config
from .db import q1
from .errors import HttpError, forbidden

COOKIE = "ldts_token"
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_uuid(s: str | None) -> bool:
    return bool(s and _UUID.match(s))


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(config.BCRYPT_ROUNDS)).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


_DUMMY = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt(config.BCRYPT_ROUNDS)).decode()


def burn_time():
    """Constant-ish work for unknown emails so login timing doesn't reveal which emails exist."""
    check_password("x", _DUMMY)


def sign_token(user_id: str) -> str:
    row = q1("SELECT token_version FROM users WHERE id=%s", (user_id,))
    return jwt.encode({"sub": user_id, "tv": row["token_version"] if row else 0, "exp": int(time.time()) + config.JWT_EXPIRES_HOURS * 3600}, config.JWT_SECRET, algorithm="HS256")


def set_auth_cookie(resp: Response, token: str):
    resp.set_cookie(COOKIE, token, httponly=True, samesite="none" if config.IS_PROD else "lax", secure=config.IS_PROD,
                    max_age=config.JWT_EXPIRES_HOURS * 3600, path="/")


def clear_auth_cookie(resp: Response):
    resp.delete_cookie(COOKIE, path="/")


@dataclass
class User:
    id: str
    email: str
    full_name: str
    is_platform_admin: bool
    ip: str | None = None


@dataclass
class Ctx:
    user: User
    business_id: str
    role: str
    permissions: list[str] = field(default_factory=list)

    def has(self, p: str) -> bool:
        return "*" in self.permissions or p in self.permissions

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


def get_user(request: Request) -> User:
    """Re-reads the user on every request so disabling an account cuts access immediately."""
    header = request.headers.get("authorization", "")
    token = request.cookies.get(COOKIE) or (header[7:] if header.startswith("Bearer ") else None)
    if not token:
        raise HttpError(401, "Please sign in", "unauthenticated")
    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HttpError(401, "Session expired. Please sign in again.", "unauthenticated")
    row = q1("SELECT id,email,full_name,is_platform_admin,status,token_version FROM users WHERE id=%s", (payload.get("sub"),)) if is_uuid(payload.get("sub")) else None
    if not row or row["status"] != "active":
        raise HttpError(401, "Account unavailable", "unauthenticated")
    if payload.get("tv") != row["token_version"]:
        raise HttpError(401, "Session expired. Please sign in again.", "unauthenticated")
    return User(str(row["id"]), row["email"], row["full_name"], row["is_platform_admin"], request.client.host if request.client else None)


def get_ctx(request: Request, user: User = Depends(get_user)) -> Ctx:
    bid = request.headers.get("x-business-id")
    if not bid:
        raise HttpError(400, "X-Business-Id header required", "bad_request")
    m = q1("""SELECT m.role, m.permissions, b.status AS bstatus FROM memberships m JOIN businesses b ON b.id=m.business_id
              WHERE m.business_id=%s AND m.user_id=%s AND m.status='active'""", (bid, user.id)) if is_uuid(bid) else None
    if not m:
        raise forbidden("You do not have access to this business")
    if m["bstatus"] != "active":
        raise forbidden("This business account is suspended")
    return Ctx(user, bid, m["role"], ["*"] if m["role"] == "owner" else list(m["permissions"]))


def need(*perms: str):
    def dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not any(ctx.has(p) for p in perms):
            raise forbidden()
        return ctx
    return dep


def owner_only(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    if not ctx.is_owner:
        raise forbidden("Only the business owner can do this")
    return ctx


def platform_admin(user: User = Depends(get_user)) -> User:
    if not user.is_platform_admin:
        raise forbidden("Platform administrators only")
    return user
