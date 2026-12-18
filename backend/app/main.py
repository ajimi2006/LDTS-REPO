"""LDTS API (FastAPI). Serves the built React app too, so one service is enough in production."""
import asyncio
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import config
from .db import close_pool, q1
from .errors import register
from .routers import auth, customers, dashboard, debts, misc, payments, portal, reports
from .security import COOKIE

log = logging.getLogger("ldts")

CSP = ("default-src 'self'; base-uri 'self'; font-src 'self' https: data:; form-action 'self'; frame-ancestors 'self'; img-src 'self' data: blob:; "
       "object-src 'none'; script-src 'self'; script-src-attr 'none'; style-src 'self' https: 'unsafe-inline'" + ("; upgrade-insecure-requests" if config.IS_PROD else ""))

# (path prefix, window seconds, max requests) per client ip. In-memory: fine for one instance; use a shared store if you scale out.
LIMITS = [("/api/auth/login", 15 * 60, 20), ("/api/auth/register", 3600, 20), ("/api/auth/forgot-password", 15 * 60, 5),
          ("/api/auth/reset-password", 15 * 60, 10), ("/api/auth/invitations", 15 * 60, 30), ("/api", 60, 600)]
_hits: dict[tuple, deque] = defaultdict(deque)


def _limited(ip: str, path: str) -> bool:
    now = time.monotonic()
    for prefix, window, mx in LIMITS:
        if path.startswith(prefix):
            dq = _hits[(ip, prefix)]
            while dq and now - dq[0] > window:
                dq.popleft()
            if len(dq) >= mx:
                return True
            dq.append(now)
    return False


async def _maintenance():
    """Hourly: refresh overdue statuses and upcoming-repayment reminders for all businesses."""
    from .debt_service import generate_reminders, sync_statuses

    def tick():
        sync_statuses()
        generate_reminders()
    while True:
        try:
            await run_in_threadpool(tick)
        except Exception:  # noqa: BLE001
            log.exception("maintenance failed")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = None
    if not config.IS_TEST:
        from .migrate import migrate
        await run_in_threadpool(migrate)
        task = asyncio.create_task(_maintenance())
    yield
    if task:
        task.cancel()
    close_pool()


def create_app() -> FastAPI:
    app = FastAPI(title="LDTS API", docs_url=None if config.IS_PROD else "/api/docs", redoc_url=None, openapi_url=None if config.IS_PROD else "/api/openapi.json", lifespan=lifespan)
    register(app)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api"):
            ip = request.client.host if request.client else "?"
            if config.RATE_LIMIT_ENABLED and _limited(ip, path):
                return JSONResponse({"error": "Too many requests. Please slow down.", "code": "rate_limited"}, status_code=429)
            # CSRF defence for cookie sessions: unsafe requests must carry a custom header that cross-site forms cannot set.
            if request.method not in ("GET", "HEAD", "OPTIONS") and request.cookies.get(COOKIE) and "authorization" not in request.headers \
                    and "x-requested-with" not in request.headers:
                return JSONResponse({"error": "Missing CSRF header", "code": "csrf"}, status_code=403)
            clen = int(request.headers.get("content-length") or 0)
            multipart = request.headers.get("content-type", "").startswith("multipart/")
            if clen > (6 * config.MAX_UPLOAD_BYTES if multipart else 200 * 1024):
                return JSONResponse({"error": "Request body too large", "code": "too_large"}, status_code=413)
        resp = await call_next(request)
        h = resp.headers
        h["Content-Security-Policy"] = CSP
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "no-referrer"
        h["X-Frame-Options"] = "SAMEORIGIN"
        h["Cross-Origin-Resource-Policy"] = "same-site"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        if config.IS_PROD:
            h["Strict-Transport-Security"] = "max-age=15552000; includeSubDomains"
        return resp

    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=True, allow_methods=["*"],
                       allow_headers=["Content-Type", "Authorization", "X-Business-Id", "X-Requested-With", "Idempotency-Key"])

    @app.get("/api/health")
    def health():
        q1("SELECT 1")
        return {"ok": True}

    for r in (auth.router, customers.router, debts.router, debts.categories_router, payments.router, dashboard.router, reports.router,
              misc.notifications_router, misc.staff_router, misc.settings_router, misc.audit_router, portal.router, misc.admin_router):
        app.include_router(r)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_404(rest: str):
        return JSONResponse({"error": "Not found", "code": "not_found"}, status_code=404)

    # Serve the built SPA when present (single-service deployment).
    index = config.WEB_DIST_DIR / "index.html"
    if index.exists():
        @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        def spa(full_path: str):
            f = (config.WEB_DIST_DIR / full_path).resolve()
            if full_path and config.WEB_DIST_DIR in f.parents and f.is_file():
                return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return app


app = create_app()
