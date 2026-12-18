"""Shared validation types and helpers (server-side validation for every input)."""
import re
from datetime import date
from typing import Annotated, Any, Optional, TypeVar

from pydantic import AfterValidator, BaseModel, BeforeValidator, StringConstraints, ValidationError

from .errors import HttpError


def _money(v: float) -> float:
    if v <= 0:
        raise ValueError("Must be greater than 0")
    if v > 100_000_000:
        raise ValueError("Amount too large")
    if abs(v * 100 - round(v * 100)) > 1e-6:
        raise ValueError("At most 2 decimal places")
    return v


def _signed_money(v: float) -> float:
    if v == 0 or abs(v) > 100_000_000 or abs(v * 100 - round(v * 100)) > 1e-6:
        raise ValueError("Invalid amount (non-zero, at most 2 decimal places)")
    return v


def _date(v: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        raise ValueError("Use YYYY-MM-DD")
    date.fromisoformat(v)  # raises ValueError for impossible dates
    return v


def _blank_to_none(v: Any):
    return None if isinstance(v, str) and v.strip() == "" else v


def _lower(v: Any):
    return v.strip().lower() if isinstance(v, str) else v


def _email(v: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v) or len(v) > 200:
        raise ValueError("Invalid email address")
    return v


def _password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("At least 8 characters")
    if len(v) > 128:
        raise ValueError("Too long")
    if not re.search(r"[A-Za-z]", v):
        raise ValueError("Must include a letter")
    if not re.search(r"[0-9]", v):
        raise ValueError("Must include a number")
    return v


def _phone(v: str) -> str:
    if not re.fullmatch(r"[0-9+\-\s()]+", v):
        raise ValueError("Invalid phone number")
    return v


Money = Annotated[float, AfterValidator(_money)]
SignedMoney = Annotated[float, AfterValidator(_signed_money)]
DateStr = Annotated[str, AfterValidator(_date)]
Email = Annotated[str, BeforeValidator(_lower), AfterValidator(_email)]
Password = Annotated[str, AfterValidator(_password)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=30), AfterValidator(_phone)]
OptEmail = Annotated[Optional[Email], BeforeValidator(_blank_to_none)]


def S(min_length: int = 0, max_length: int = 500):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


M = TypeVar("M", bound=BaseModel)


def validate(model: type[M], data: Any) -> M:
    """Validate a dict (e.g. parsed multipart form or query dict) -> HTTP 422 with field details."""
    try:
        return model.model_validate(data)
    except ValidationError as e:
        details = []
        for err in e.errors():
            details.append({"path": ".".join(str(x) for x in err["loc"]), "message": err["msg"].replace("Value error, ", "")})
        raise HttpError(422, "Validation failed", "validation", details)
