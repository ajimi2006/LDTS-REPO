from typing import Literal, Optional

from pydantic import BaseModel, Field

from .db import q1, q
from .errors import bad_request
from .schedule import build_schedule, validate_custom_schedule
from .schemas import DateStr, Money, S


class CustomItem(BaseModel):
    dueDate: DateStr
    amount: Money


class AgreementIn(BaseModel):
    type: Literal["one_time", "instalment", "flexible"]
    frequency: Optional[Literal["weekly", "biweekly", "monthly", "custom"]] = None
    expectedAmount: Optional[Money] = None
    instalmentCount: Optional[int] = Field(None, ge=1, le=600)
    firstDueDate: Optional[DateStr] = None
    finalDueDate: Optional[DateStr] = None
    details: Optional[S(0, 2000)] = None
    customSchedule: Optional[list[CustomItem]] = Field(None, max_length=600)


def write_agreement(db, *, business_id: str, debt_id: str, a: AgreementIn, schedule_total: float, paid_baseline: float,
                    user_id: str, reason: str | None = None, debt_due_date: str | None = None) -> dict:
    """Insert a new agreement version (+ schedule), superseding any current one. Returns the due date to store on the debt."""
    items: list[dict] = []
    due_date = debt_due_date
    if a.type == "one_time":
        d = a.firstDueDate or debt_due_date
        if not d:
            raise bad_request("A one-time repayment needs a due date")
        items = [{"seq": 1, "due_date": d, "amount": schedule_total}]
        due_date = d
    elif a.type == "instalment":
        if a.frequency == "custom":
            if not a.customSchedule:
                raise bad_request("Provide the custom schedule")
            items = validate_custom_schedule(schedule_total, [{"due_date": i.dueDate, "amount": i.amount} for i in a.customSchedule])
        else:
            if not a.firstDueDate:
                raise bad_request("Provide the first instalment date")
            if not a.frequency:
                raise bad_request("Choose a repayment frequency")
            items = build_schedule(schedule_total, a.firstDueDate, a.frequency, a.instalmentCount, a.expectedAmount)
        due_date = items[-1]["due_date"]
    else:  # flexible: no fixed instalments; an optional agreed end date drives overdue
        due_date = a.finalDueDate or debt_due_date

    prev = q1("SELECT max(version) AS v FROM repayment_agreements WHERE debt_id=%s", (debt_id,), db)
    version = ((prev or {}).get("v") or 0) + 1
    q("UPDATE repayment_agreements SET is_current=false, superseded_at=now() WHERE debt_id=%s AND is_current", (debt_id,), db)
    ag = q1("""INSERT INTO repayment_agreements(business_id,debt_id,version,type,frequency,expected_amount,instalment_count,first_due_date,final_due_date,details,change_reason,paid_baseline,created_by)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (business_id, debt_id, version, a.type, a.frequency if a.type == "instalment" else None,
             a.expectedAmount if a.expectedAmount else (items[0]["amount"] if len(items) > 1 else None),
             len(items) if a.type == "instalment" else None, items[0]["due_date"] if items else None, due_date, a.details, reason, paid_baseline, user_id), db)
    for it in items:
        q("INSERT INTO scheduled_repayments(business_id,debt_id,agreement_id,seq,due_date,amount) VALUES(%s,%s,%s,%s,%s,%s)",
          (business_id, debt_id, ag["id"], it["seq"], it["due_date"], it["amount"]), db)
    return {"agreement_id": ag["id"], "version": version, "due_date": due_date}


def allocate_schedule(items: list[dict], paid_since_agreement: float) -> list[dict]:
    """Allocate confirmed payments across schedule items in order (oldest instalment first)."""
    left = round(paid_since_agreement * 100)
    out = []
    for i in items:
        amt = round(i["amount"] * 100)
        paid = max(0, min(left, amt))
        left -= paid
        out.append({**i, "paid": paid / 100, "remaining": (amt - paid) / 100})
    return out
