from datetime import datetime
from zoneinfo import ZoneInfo

from . import config
from .db import q, q1
from .notify import notify

TODAY_SQL = f"(now() AT TIME ZONE '{config.TIMEZONE}')::date"


def today() -> str:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date().isoformat()


# Status a *live* debt should have. pending / cancelled / written_off are manual states and never auto-changed.
#   balance <= 0 -> paid | due date passed, or instalments due so far exceed payments -> overdue | some payment -> partially_paid | else unpaid
_COMPUTED = f"""
  CASE
    WHEN b.balance <= 0 THEN 'paid'
    WHEN (d.due_date IS NOT NULL AND d.due_date < {TODAY_SQL})
      OR COALESCE((SELECT sum(s.amount) + max(ra.paid_baseline) > b.confirmed_paid FROM scheduled_repayments s
                   JOIN repayment_agreements ra ON ra.id = s.agreement_id AND ra.is_current
                   WHERE s.debt_id = d.id AND s.due_date < {TODAY_SQL}), false) THEN 'overdue'
    WHEN b.confirmed_paid > 0 THEN 'partially_paid'
    ELSE 'unpaid'
  END"""


def sync_statuses(business_id: str | None = None, debt_id: str | None = None, db=None) -> int:
    rows = q(f"""SELECT * FROM (
       SELECT d.id, d.business_id, d.customer_id, d.reference, d.status AS old_status, {_COMPUTED} AS new_status, b.balance
       FROM debts d JOIN debt_balances b ON b.debt_id = d.id
       WHERE d.status NOT IN ('pending','cancelled','written_off')
         AND (%(b)s::uuid IS NULL OR d.business_id = %(b)s::uuid) AND (%(d)s::uuid IS NULL OR d.id = %(d)s::uuid)
     ) x WHERE old_status <> new_status""", {"b": business_id, "d": debt_id}, db)
    for r in rows:
        q("UPDATE debts SET status=%s, updated_at=now() WHERE id=%s", (r["new_status"], r["id"]), db)
        if r["new_status"] == "overdue":
            key = f"overdue:{r['id']}:{today()}"
            notify(db, r["business_id"], "debt_overdue", f"Overdue: {r['reference']}", f"Outstanding balance {r['balance']:.2f} is overdue.", f"/app/debts/{r['id']}", dedupe_key=key)
            notify(db, r["business_id"], "debt_overdue", f"Payment overdue: {r['reference']}", f"Your outstanding balance of {r['balance']:.2f} is overdue.",
                   f"/portal/debts/{r['id']}", customer_id=r["customer_id"], dedupe_key=key)
    return len(rows)


def generate_reminders(business_id: str | None = None, db=None):
    """In-app upcoming-repayment reminders (staff + customer) for instalments still owed, within each business's lead time."""
    rows = q(f"""SELECT o.id, o.due_date, o.remaining, o.business_id, o.debt_id, o.customer_id, d.reference
       FROM open_instalments o JOIN debts d ON d.id=o.debt_id JOIN business_settings st ON st.business_id=o.business_id
       WHERE (%(b)s::uuid IS NULL OR o.business_id = %(b)s::uuid)
         AND o.due_date >= {TODAY_SQL} AND o.due_date <= {TODAY_SQL} + st.reminder_days_before""", {"b": business_id}, db)
    for r in rows:
        body = f"{r['remaining']:.2f} due on {r['due_date']}."
        notify(db, r["business_id"], "upcoming_repayment", f"Upcoming repayment: {r['reference']}", body, f"/app/debts/{r['debt_id']}", dedupe_key=f"upcoming:{r['id']}")
        notify(db, r["business_id"], "upcoming_repayment", f"Repayment due soon: {r['reference']}", body, f"/portal/debts/{r['debt_id']}",
               customer_id=r["customer_id"], dedupe_key=f"upcoming:{r['id']}")


def lock_debt(db, business_id: str, debt_id: str):
    """Row lock for the rest of the transaction: serialises concurrent payments on one debt."""
    return q1("SELECT * FROM debts WHERE id=%s AND business_id=%s FOR UPDATE", (debt_id, business_id), db)


def get_balance(debt_id: str, db=None) -> dict:
    return q1("SELECT original_amount, confirmed_paid, pending_paid, adjustments, balance FROM debt_balances WHERE debt_id=%s", (debt_id,), db)


def next_reference(db, business_id: str, table: str, prefix: str) -> str:
    assert table in ("debts", "payments")
    q("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{table}:{business_id}",), db)
    r = q1(f"SELECT count(*)::int AS n FROM {table} WHERE business_id=%s", (business_id,), db)
    return f"{prefix}-{datetime.now(ZoneInfo(config.TIMEZONE)).year}-{r['n'] + 1:05d}"
