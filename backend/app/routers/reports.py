import csv
import io
from datetime import date, datetime, timedelta
from typing import Any, Callable, Literal, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from .. import config
from ..db import q, q1
from ..debt_service import sync_statuses, today
from ..errors import HttpError, not_found
from ..pdf import money, report_pdf
from ..schemas import DateStr, S, validate
from ..security import Ctx, is_uuid, need

router = APIRouter(prefix="/api/reports", tags=["reports"])

Col = dict  # {key, label, type?}


def col(key, label, type_=None) -> Col:
    return {"key": key, "label": label, **({"type": type_} if type_ else {})}


def S_(label, value, type_="money"):
    return {"label": label, "value": value, "type": type_}


def total(rows, k) -> float:
    return round(sum(float(r.get(k) or 0) for r in rows) * 100) / 100


class F(BaseModel):
    bid: str
    from_: str
    to: str
    search: Optional[str] = None
    customerId: Optional[str] = None
    categoryId: Optional[str] = None


def params(f: F) -> dict:
    return {"bid": f.bid, "from": f.from_, "to": f.to, "s": f"%{f.search}%" if f.search else None, "cu": f.customerId, "ca": f.categoryId}


DEBT_ROWS = """d.reference, c.full_name AS customer, d.description, cat.name AS category, d.transaction_date, d.due_date, d.original_amount::float AS original_amount,
  b.confirmed_paid::float AS paid, b.balance::float AS balance, d.status"""
DEBT_FROM = "FROM debts d JOIN debt_balances b ON b.debt_id=d.id JOIN customers c ON c.id=d.customer_id LEFT JOIN debt_categories cat ON cat.id=d.category_id"
DEBT_FILTER = """d.business_id=%(bid)s AND d.transaction_date BETWEEN %(from)s AND %(to)s AND (%(s)s::text IS NULL OR d.reference ILIKE %(s)s OR c.full_name ILIKE %(s)s OR d.description ILIKE %(s)s)
  AND (%(cu)s::uuid IS NULL OR d.customer_id=%(cu)s::uuid) AND (%(ca)s::uuid IS NULL OR d.category_id=%(ca)s::uuid)"""

DEBT_COLS = [col("reference", "Reference"), col("customer", "Customer"), col("description", "Description"), col("category", "Category"), col("transaction_date", "Date", "date"),
             col("due_date", "Due", "date"), col("original_amount", "Original", "money"), col("paid", "Paid", "money"), col("balance", "Balance", "money"), col("status", "Status")]


def outstanding(f, owner):
    rows = q(f"SELECT {DEBT_ROWS} {DEBT_FROM} WHERE {DEBT_FILTER} AND d.status IN ('unpaid','partially_paid','overdue') ORDER BY b.balance DESC", params(f))
    return {"title": "Outstanding debt report", "columns": DEBT_COLS, "rows": rows, "summary": [S_("Debts", len(rows), "number"), S_("Total outstanding", total(rows, "balance"))],
            "chart": {"type": "bar", "labelKey": "customer", "valueKey": "balance"}}


def overdue(f, owner):
    rows = q(f"""SELECT {DEBT_ROWS}, GREATEST(0, (now() AT TIME ZONE '{config.TIMEZONE}')::date - d.due_date)::int AS days_overdue {DEBT_FROM}
                 WHERE {DEBT_FILTER} AND d.status='overdue' ORDER BY d.due_date""", params(f))
    return {"title": "Overdue debt report", "columns": [*DEBT_COLS, col("days_overdue", "Days overdue", "number")], "rows": rows,
            "summary": [S_("Overdue debts", len(rows), "number"), S_("Overdue balance", total(rows, "balance"))], "chart": {"type": "bar", "labelKey": "customer", "valueKey": "balance"}}


def customer_debt(f, owner):
    rows = q("""SELECT c.full_name AS customer, c.phone, count(d.id)::int AS debts, COALESCE(sum(d.original_amount),0)::float AS original_amount,
                  COALESCE(sum(b.confirmed_paid),0)::float AS paid, COALESCE(sum(b.balance) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue')),0)::float AS balance
                FROM customers c LEFT JOIN debts d ON d.customer_id=c.id AND d.transaction_date BETWEEN %(from)s AND %(to)s LEFT JOIN debt_balances b ON b.debt_id=d.id
                WHERE c.business_id=%(bid)s AND (%(s)s::text IS NULL OR c.full_name ILIKE %(s)s OR c.phone ILIKE %(s)s) AND (%(cu)s::uuid IS NULL OR c.id=%(cu)s::uuid)
                GROUP BY c.id HAVING count(d.id)>0 ORDER BY balance DESC""", params(f))
    return {"title": "Customer debt report",
            "columns": [col("customer", "Customer"), col("phone", "Phone"), col("debts", "Debts", "number"), col("original_amount", "Original", "money"), col("paid", "Repaid", "money"), col("balance", "Outstanding", "money")],
            "rows": rows, "summary": [S_("Customers", len(rows), "number"), S_("Total outstanding", total(rows, "balance")), S_("Total repaid", total(rows, "paid"))],
            "chart": {"type": "bar", "labelKey": "customer", "valueKey": "balance"}}


def payment_history(f, owner):
    rows = q("""SELECT p.payment_date, p.reference, c.full_name AS customer, d.reference AS debt, p.method, p.amount::float AS amount, p.status, u.full_name AS recorded_by
                FROM payments p JOIN customers c ON c.id=p.customer_id JOIN debts d ON d.id=p.debt_id LEFT JOIN users u ON u.id=p.recorded_by
                WHERE p.business_id=%(bid)s AND p.payment_date BETWEEN %(from)s AND %(to)s AND (%(s)s::text IS NULL OR p.reference ILIKE %(s)s OR c.full_name ILIKE %(s)s OR d.reference ILIKE %(s)s)
                  AND (%(cu)s::uuid IS NULL OR p.customer_id=%(cu)s::uuid) ORDER BY p.payment_date DESC, p.created_at DESC""", params(f))
    return {"title": "Payment history report",
            "columns": [col("payment_date", "Date", "date"), col("reference", "Reference"), col("customer", "Customer"), col("debt", "Debt"), col("method", "Method"), col("amount", "Amount", "money"),
                        col("status", "Status"), col("recorded_by", "Recorded by")],
            "rows": rows, "summary": [S_("Payments", len(rows), "number"), S_("Confirmed total", total([r for r in rows if r["status"] == "confirmed"], "amount"))]}


def collections(f, owner):
    rows = q("""SELECT to_char(date_trunc('month', payment_date),'YYYY-MM') AS period, p.method, count(*)::int AS payments, sum(amount)::float AS collected
                FROM payments p WHERE p.business_id=%(bid)s AND p.status='confirmed' AND p.payment_date BETWEEN %(from)s AND %(to)s GROUP BY 1,2 ORDER BY 1,2""", params(f))
    return {"title": "Collection report", "columns": [col("period", "Month"), col("method", "Method"), col("payments", "Payments", "number"), col("collected", "Collected", "money")],
            "rows": rows, "summary": [S_("Payments", sum(r["payments"] for r in rows), "number"), S_("Total collected", total(rows, "collected"))],
            "chart": {"type": "bar", "labelKey": "period", "valueKey": "collected"}}


def completed(f, owner):
    rows = q(f"""SELECT {DEBT_ROWS}, (SELECT max(p.payment_date) FROM payments p WHERE p.debt_id=d.id AND p.status='confirmed') AS settled_on {DEBT_FROM}
                 WHERE {DEBT_FILTER} AND d.status='paid' ORDER BY settled_on DESC""", params(f))
    return {"title": "Completed debt report", "columns": [*DEBT_COLS[:7], col("settled_on", "Settled on", "date")], "rows": rows,
            "summary": [S_("Completed debts", len(rows), "number"), S_("Total value", total(rows, "original_amount"))]}


def categories(f, owner):
    rows = q(f"""SELECT COALESCE(cat.name,'Uncategorised') AS category, count(*)::int AS debts, sum(d.original_amount)::float AS original_amount, sum(b.confirmed_paid)::float AS paid,
                   COALESCE(sum(b.balance) FILTER (WHERE d.status IN ('unpaid','partially_paid','overdue')),0)::float AS outstanding
                 {DEBT_FROM} WHERE {DEBT_FILTER} GROUP BY 1 ORDER BY outstanding DESC""", params(f))
    return {"title": "Transaction category report",
            "columns": [col("category", "Category"), col("debts", "Debts", "number"), col("original_amount", "Original", "money"), col("paid", "Paid", "money"), col("outstanding", "Outstanding", "money")],
            "rows": rows, "summary": [S_("Categories", len(rows), "number"), S_("Total outstanding", total(rows, "outstanding"))], "chart": {"type": "pie", "labelKey": "category", "valueKey": "outstanding"}}


def employee_activity(f, owner):
    if not owner:
        raise HttpError(403, "Only the owner can view employee activity", "forbidden")
    rows = q("""SELECT COALESCE(a.actor_label,'System') AS user_name, count(*)::int AS actions,
                  count(*) FILTER (WHERE a.action LIKE 'payment.recorded%%')::int AS payments_recorded, count(*) FILTER (WHERE a.action='debt.created')::int AS debts_created,
                  count(*) FILTER (WHERE a.action LIKE 'customer.%%')::int AS customer_actions, max(a.created_at) AS last_active
                FROM audit_logs a WHERE a.business_id=%(bid)s AND a.created_at::date BETWEEN %(from)s AND %(to)s GROUP BY 1 ORDER BY actions DESC""", params(f))
    return {"title": "Employee activity report",
            "columns": [col("user_name", "User"), col("actions", "Actions", "number"), col("payments_recorded", "Payments recorded", "number"), col("debts_created", "Debts created", "number"),
                        col("customer_actions", "Customer actions", "number"), col("last_active", "Last active", "date")],
            "rows": rows, "summary": [S_("Active users", len(rows), "number")], "chart": {"type": "bar", "labelKey": "user_name", "valueKey": "actions"}}


REPORTS: dict[str, Callable[[F, bool], dict]] = {
    "outstanding": outstanding, "overdue": overdue, "customer-debt": customer_debt, "payment-history": payment_history,
    "collections": collections, "completed": completed, "categories": categories, "employee-activity": employee_activity,
}


def _cell(v: Any) -> str:
    s = "" if v is None else v.isoformat() if isinstance(v, (datetime, date)) else str(v)
    if s and s[0] in "=+-@\t\r":
        s = "'" + s  # neutralise spreadsheet formula injection
    return s


def _fmt(c: Col, v: Any) -> str:
    if v is None:
        return ""
    if c.get("type") == "money":
        return f"{float(v):.2f}"
    if c.get("type") == "date":
        return (v.isoformat() if isinstance(v, (datetime, date)) else str(v))[:10]
    return str(v)


class ReportQ(BaseModel):
    from_: Optional[DateStr] = None
    to: Optional[DateStr] = None
    search: Optional[S(0, 100)] = None
    customerId: Optional[str] = None
    categoryId: Optional[str] = None
    format: Literal["json", "csv", "pdf"] = "json"


@router.get("/{rtype}")
def report(rtype: str, request: Request, ctx: Ctx = Depends(need("reports.view"))):
    fn = REPORTS.get(rtype)
    if not fn:
        raise not_found("Unknown report")
    qp = dict(request.query_params)
    if "from" in qp:
        qp["from_"] = qp.pop("from")
    f = validate(ReportQ, qp)
    if any(x and not is_uuid(x) for x in (f.customerId, f.categoryId)):
        raise HttpError(422, "Validation failed", "validation", [{"path": "query", "message": "Invalid id"}])
    to = f.to or today()
    frm = f.from_ or ((date.fromisoformat(to) - timedelta(days=365)).isoformat() if rtype == "collections" else "2000-01-01")
    sync_statuses(business_id=ctx.business_id)
    biz = q1("SELECT name,currency FROM businesses WHERE id=%s", (ctx.business_id,))
    r = fn(F(bid=ctx.business_id, from_=frm, to=to, search=f.search, customerId=f.customerId, categoryId=f.categoryId), ctx.role == "owner")

    if f.format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow([_cell(c["label"]) for c in r["columns"]])
        for row in r["rows"]:
            w.writerow([_cell(row.get(c["key"])) for c in r["columns"]])
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{rtype}-report.csv"'})
    if f.format == "pdf":
        summary = [f"{s['label']}: {money(s['value'], biz['currency']) if s['type'] == 'money' else s['value']}" for s in r["summary"]]
        return report_pdf(filename=f"{rtype}-report.pdf", business=biz["name"], title=r["title"], period=f"Period {frm} to {to}  ·  generated {date.today().isoformat()}",
                          summary=summary, columns=r["columns"], rows=[[_fmt(c, row.get(c["key"])) for c in r["columns"][:8]] for row in r["rows"]])
    return {**r, "range": {"from": frm, "to": to}, "currency": biz["currency"]}
