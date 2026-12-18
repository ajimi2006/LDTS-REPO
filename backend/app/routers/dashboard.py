from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Request

from ..db import q, q1
from ..debt_service import TODAY_SQL, generate_reminders, sync_statuses, today
from ..schemas import validate
from ..security import Ctx, need
from ..schemas import DateStr
from pydantic import BaseModel

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


class RangeQ(BaseModel):
    from_: Optional[DateStr] = None
    to: Optional[DateStr] = None


@router.get("")
def dashboard(request: Request, ctx: Ctx = Depends(need("debts.view", "payments.view", "reports.view"))):
    qp = dict(request.query_params)
    if "from" in qp:
        qp["from_"] = qp.pop("from")
    f = validate(RangeQ, qp)
    bid = ctx.business_id
    to = f.to or today()
    frm = f.from_ or (date.fromisoformat(to) - timedelta(days=29)).isoformat()
    sync_statuses(business_id=bid)
    generate_reminders(bid)
    p = {"bid": bid, "from": frm, "to": to}

    totals = q1("""SELECT
        COALESCE(sum(b.balance) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue')),0)::float AS outstanding,
        count(*) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue'))::int AS active_debts,
        count(*) FILTER (WHERE d.status='overdue')::int AS overdue_count,
        COALESCE(sum(b.balance) FILTER (WHERE d.status='overdue'),0)::float AS overdue_amount,
        count(*) FILTER (WHERE d.status='paid')::int AS completed_debts
      FROM debts d JOIN debt_balances b ON b.debt_id=d.id WHERE d.business_id=%(bid)s""", p)
    cust = q1("SELECT count(*)::int AS n FROM customers WHERE business_id=%(bid)s AND status<>'inactive'", p)
    coll = q1("SELECT COALESCE(sum(amount),0)::float AS collected, count(*)::int AS n FROM payments WHERE business_id=%(bid)s AND status='confirmed' AND payment_date BETWEEN %(from)s AND %(to)s", p)
    pend = q1("SELECT count(*)::int AS n, COALESCE(sum(amount),0)::float AS amount FROM payments WHERE business_id=%(bid)s AND status='pending'", p)

    days = (date.fromisoformat(to) - date.fromisoformat(frm)).days
    unit = "month" if days > 92 else "day"
    p["fmt"] = "YYYY-MM" if unit == "month" else "YYYY-MM-DD"
    trend = q(f"""SELECT to_char(date_trunc('{unit}', payment_date), %(fmt)s) AS label, sum(amount)::float AS collected
                  FROM payments WHERE business_id=%(bid)s AND status='confirmed' AND payment_date BETWEEN %(from)s AND %(to)s
                  GROUP BY 1, date_trunc('{unit}', payment_date) ORDER BY date_trunc('{unit}', payment_date)""", p)
    by_status = q("SELECT d.status, count(*)::int AS count, COALESCE(sum(b.balance),0)::float AS balance FROM debts d JOIN debt_balances b ON b.debt_id=d.id WHERE d.business_id=%(bid)s GROUP BY d.status", p)
    upcoming = q(f"""SELECT o.due_date, o.remaining::float AS amount, d.id AS debt_id, d.reference, c.full_name AS customer_name
                     FROM open_instalments o JOIN debts d ON d.id=o.debt_id JOIN customers c ON c.id=d.customer_id
                     WHERE o.business_id=%(bid)s AND o.due_date BETWEEN {TODAY_SQL} AND {TODAY_SQL} + 14 ORDER BY o.due_date LIMIT 8""", p)
    upcoming_final = q(f"""SELECT d.due_date, b.balance::float AS amount, d.id AS debt_id, d.reference, c.full_name AS customer_name, b.balance::float
                           FROM debts d JOIN customers c ON c.id=d.customer_id JOIN debt_balances b ON b.debt_id=d.id
                           WHERE d.business_id=%(bid)s AND d.status IN ('unpaid','partially_paid') AND d.due_date BETWEEN {TODAY_SQL} AND {TODAY_SQL} + 14
                             AND NOT EXISTS (SELECT 1 FROM scheduled_repayments s JOIN repayment_agreements ra ON ra.id=s.agreement_id AND ra.is_current WHERE s.debt_id=d.id)
                           ORDER BY d.due_date LIMIT 8""", p)
    recent_debts = q("SELECT d.id,d.reference,d.description,d.original_amount::float,d.status,d.transaction_date,c.full_name AS customer_name FROM debts d JOIN customers c ON c.id=d.customer_id WHERE d.business_id=%(bid)s ORDER BY d.created_at DESC LIMIT 6", p)
    recent_payments = q("SELECT p.id,p.reference,p.amount::float,p.status,p.payment_date,p.method,c.full_name AS customer_name FROM payments p JOIN customers c ON c.id=p.customer_id WHERE p.business_id=%(bid)s ORDER BY p.created_at DESC LIMIT 6", p)

    return {"range": {"from": frm, "to": to, "unit": unit},
            "totals": {**totals, "customers": cust["n"], "collected": coll["collected"], "collectedCount": coll["n"], "pendingPayments": pend["n"], "pendingAmount": pend["amount"]},
            "trend": trend, "byStatus": by_status, "upcoming": sorted(upcoming + upcoming_final, key=lambda r: r["due_date"])[:8],
            "recentDebts": recent_debts, "recentPayments": recent_payments}
