from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import psycopg.errors as pge
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config


class HttpError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None, details=None):
        self.status, self.message, self.code, self.details = status, message, code, details


def bad_request(m, d=None): return HttpError(400, m, "bad_request", d)
def forbidden(m="You do not have permission to do this"): return HttpError(403, m, "forbidden")
def not_found(m="Not found"): return HttpError(404, m, "not_found")
def conflict(m): return HttpError(409, m, "conflict")


def _body(message, code, details=None):
    return {"error": message, "code": code, "details": details}


def _validation_details(errors) -> list[dict]:
    out = []
    for e in errors:
        loc = [str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path", "form")]
        out.append({"path": ".".join(loc), "message": e.get("msg", "Invalid").replace("Value error, ", "")})
    return out


def register(app: FastAPI):
    @app.exception_handler(HttpError)
    async def _h(_: Request, e: HttpError):
        return JSONResponse(_body(e.message, e.code, e.details), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _v(_: Request, e: RequestValidationError):
        return JSONResponse(_body("Validation failed", "validation", _validation_details(e.errors())), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _s(_: Request, e: StarletteHTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(e.status_code, "error")
        return JSONResponse(_body("Not found" if e.status_code == 404 else str(e.detail), code), status_code=e.status_code)

    @app.exception_handler(pge.UniqueViolation)
    async def _u(_: Request, e):
        return JSONResponse(_body("A record with these details already exists", "duplicate"), status_code=409)

    @app.exception_handler(pge.ForeignKeyViolation)
    async def _f(_: Request, e):
        return JSONResponse(_body("Referenced record does not exist or is in use", "reference"), status_code=409)

    @app.exception_handler(pge.InvalidTextRepresentation)
    async def _i(_: Request, e):
        return JSONResponse(_body("Not found", "not_found"), status_code=404)  # malformed id in a path

    @app.exception_handler(Exception)
    async def _x(_: Request, e: Exception):
        if not config.IS_TEST:
            import logging
            logging.getLogger("ldts").exception("Unhandled error", exc_info=e)
        return JSONResponse(_body("Something went wrong. Please try again.", "internal"), status_code=500)
