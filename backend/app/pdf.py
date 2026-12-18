import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from fastapi.responses import Response


def money(n, cur="MYR") -> str:
    return f"{cur} {float(n):,.2f}"


def _respond(buf: bytes, filename: str) -> Response:
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in filename)
    return Response(buf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{safe}"'})


def receipt_pdf(r: dict) -> Response:
    ss = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=ss["Title"], alignment=0, fontSize=20, textColor=colors.HexColor("#0f172a"))
    sub = ParagraphStyle("s", parent=ss["Normal"], textColor=colors.HexColor("#64748b"), fontSize=11)
    big = ParagraphStyle("b", parent=ss["Normal"], fontSize=16, leading=22)
    small = ParagraphStyle("m", parent=ss["Normal"], fontSize=9, textColor=colors.HexColor("#94a3b8"))
    rows = [["Receipt no.", r["reference"]], ["Payment date", r["date"]], ["Received from", r["customer"]],
            ["For", f"{r['debt_ref']} - {r['description']}"], ["Method", r["method"].replace("_", " ")]]
    if r.get("recorded_by"):
        rows.append(["Recorded by", r["recorded_by"]])
    t = Table([[Paragraph(a, ss["Normal"]), Paragraph(str(b), ss["Normal"])] for a, b in rows], colWidths=[40 * mm, 120 * mm])
    t.setStyle(TableStyle([("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#64748b")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=48, bottomMargin=48, title=f"Receipt {r['reference']}").build([
        Paragraph(_esc(r["business"]), h), Paragraph("PAYMENT RECEIPT", sub), Spacer(1, 16), t, Spacer(1, 16),
        Paragraph(f"Amount received: {money(r['amount'], r['currency'])}", big),
        Paragraph(f"Balance remaining on this record: {money(r['balance'], r['currency'])}", ss["Normal"]), Spacer(1, 30),
        Paragraph("This receipt was generated electronically by LDTS and reflects confirmed payments at the time of download.", small)])
    return _respond(buf.getvalue(), f"receipt-{r['reference']}.pdf")


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def report_pdf(*, filename: str, business: str, title: str, period: str, summary: list[str], columns: list[dict], rows: list[list[str]]) -> Response:
    ss = getSampleStyleSheet()
    cols = columns[:8]
    width = A4[0] - 96
    cw = width / max(len(cols), 1)
    cell = ParagraphStyle("c", parent=ss["Normal"], fontSize=7.5, leading=9)
    head = ParagraphStyle("hd", parent=cell, fontName="Helvetica-Bold")
    data = [[Paragraph(_esc(c["label"]), head) for c in cols]] + [[Paragraph(_esc(v[:80]), cell) for v in row[:8]] for row in rows]
    t = Table(data, colWidths=[cw] * len(cols), repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story = [Paragraph(f"{_esc(business)} - {_esc(title)}", ss["Heading2"]), Paragraph(_esc(period), ParagraphStyle("p", parent=cell, textColor=colors.HexColor("#64748b"))), Spacer(1, 8)]
    story += [Paragraph(_esc(s), ss["Normal"]) for s in summary] + [Spacer(1, 10), t]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=48, bottomMargin=48, title=title).build(story)
    return _respond(buf.getvalue(), filename)
