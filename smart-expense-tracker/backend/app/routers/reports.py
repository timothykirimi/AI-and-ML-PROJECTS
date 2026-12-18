import io
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Expense, User
from ..services import (budget_statuses, month_bounds, month_key, previous_months,
                        spent_in_month, user_categories)

router = APIRouter(prefix="/reports", tags=["reports"])
MONTH_RE = r"^\d{4}-(0[1-9]|1[0-2])$"


def build_summary(db: Session, user_id: int, month: str) -> dict:
    start, end = month_bounds(month)
    where = (Expense.user_id == user_id, Expense.spent_on >= start, Expense.spent_on < end)
    names = {c.id: c.name for c in user_categories(db, user_id)}

    rows = db.execute(
        select(Expense.category_id, func.sum(Expense.amount)).where(*where).group_by(Expense.category_id)
    ).all()
    total = sum(float(r[1]) for r in rows)
    by_category = sorted(
        ({"category_id": cid, "name": names.get(cid, "Uncategorized"), "total": float(t),
          "percent": round(float(t) / total * 100, 1) if total else 0.0} for cid, t in rows),
        key=lambda x: x["total"], reverse=True,
    )
    day_rows = db.execute(
        select(Expense.spent_on, func.sum(Expense.amount)).where(*where)
        .group_by(Expense.spent_on).order_by(Expense.spent_on)
    ).all()
    return {
        "month": month,
        "total": total,
        "by_category": by_category,
        "by_day": [{"day": d.isoformat(), "total": float(t)} for d, t in day_rows],
        "budgets": budget_statuses(db, user_id, month),
    }


@router.get("/summary")
def summary(month: str | None = Query(None, pattern=MONTH_RE),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_summary(db, user.id, month or month_key(date.today()))


@router.get("/trend")
def trend(months: int = Query(6, ge=2, le=12), end_month: str | None = Query(None, pattern=MONTH_RE),
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    end_month = end_month or month_key(date.today())
    return [{"month": m, "total": spent_in_month(db, user.id, m)} for m in previous_months(end_month, months)]


@router.get("/export/pdf")
def export_pdf(month: str | None = Query(None, pattern=MONTH_RE),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    month = month or month_key(date.today())
    s = build_summary(db, user.id, month)
    start, end = month_bounds(month)
    names = {c.id: c.name for c in user_categories(db, user.id)}
    expenses = db.scalars(
        select(Expense).where(Expense.user_id == user.id, Expense.spent_on >= start, Expense.spent_on < end)
        .order_by(Expense.spent_on)
    ).all()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    st = getSampleStyleSheet()
    grid = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
    ])
    story = [
        Paragraph("Smart Expense Tracker — Monthly Report", st["Title"]),
        Paragraph(f"{user.full_name} &nbsp;|&nbsp; {start.strftime('%B %Y')}", st["Normal"]),
        Spacer(1, 12),
        Paragraph(f"<b>Total spent:</b> KES {s['total']:,.2f}", st["Heading3"]),
        Paragraph("Spending by category", st["Heading2"]),
    ]
    cat_rows = [["Category", "Share", "Amount (KES)"]] + [
        [c["name"], f"{c['percent']}%", f"{c['total']:,.2f}"] for c in s["by_category"]
    ]
    t = Table(cat_rows, colWidths=[8*cm, 3*cm, 5*cm]); t.setStyle(grid); story.append(t)
    if s["budgets"]:
        story += [Spacer(1, 12), Paragraph("Budget status", st["Heading2"])]
        b_rows = [["Budget", "Limit", "Spent", "Used", "Status"]] + [
            [b["category_name"], f"{b['limit_amount']:,.0f}", f"{b['spent']:,.0f}",
             f"{b['percent']}%", b["status"].upper()] for b in s["budgets"]
        ]
        t = Table(b_rows, colWidths=[5*cm, 3*cm, 3*cm, 2.5*cm, 3*cm]); t.setStyle(grid); story.append(t)
    story += [Spacer(1, 12), Paragraph("All transactions", st["Heading2"])]
    e_rows = [["Date", "Description", "Category", "Amount (KES)"]] + [
        [e.spent_on.isoformat(), (e.description or "-")[:34], names.get(e.category_id, "-"),
         f"{float(e.amount):,.2f}"] for e in expenses
    ]
    t = Table(e_rows, colWidths=[2.7*cm, 6.3*cm, 4*cm, 3.5*cm], repeatRows=1); t.setStyle(grid); story.append(t)
    doc.build(story)
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="expenses_{month}.pdf"'})
