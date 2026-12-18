import calendar
from datetime import date, timedelta
from math import ceil

from .errors import bad_request


def _p(s: str) -> date:
    return date.fromisoformat(s)


def add_days(d: str, n: int) -> str:
    return (_p(d) + timedelta(days=n)).isoformat()


def add_months(d: str, months: int) -> str:
    x = _p(d)
    total = x.year * 12 + (x.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    return date(y, m, min(x.day, calendar.monthrange(y, m)[1])).isoformat()


def build_schedule(total: float, first_due: str, frequency: str, count: int | None = None, expected_amount: float | None = None) -> list[dict]:
    """Instalment schedule; the last instalment absorbs rounding so the schedule sums exactly to the total."""
    if frequency == "custom":
        raise bad_request("Custom frequency needs an explicit schedule")
    c = lambda n: round(n * 100)  # noqa: E731
    given_count = count
    if not count and expected_amount:
        count = ceil(c(total) / c(expected_amount))
    if not count or count < 1:
        raise bad_request("Provide the number of instalments or an expected instalment amount")
    if count > 600:
        raise bad_request("Too many instalments")
    total_c = c(total)
    base = c(expected_amount) if (expected_amount and not given_count) else total_c // count
    items, remaining = [], total_c
    for i in range(count):
        last = i == count - 1
        amt = remaining if last else min(base, remaining)
        if amt <= 0:
            break
        due = add_days(first_due, 7 * i) if frequency == "weekly" else add_days(first_due, 14 * i) if frequency == "biweekly" else add_months(first_due, i)
        items.append({"seq": i + 1, "due_date": due, "amount": amt / 100})
        remaining -= amt
    return items


def validate_custom_schedule(total: float, items: list[dict]) -> list[dict]:
    if not items:
        raise bad_request("Custom schedule needs at least one item")
    if sum(round(i["amount"] * 100) for i in items) != round(total * 100):
        raise bad_request("Custom schedule amounts must add up to the debt amount")
    ordered = sorted(items, key=lambda i: i["due_date"])
    return [{"seq": n + 1, "due_date": i["due_date"], "amount": i["amount"]} for n, i in enumerate(ordered)]
