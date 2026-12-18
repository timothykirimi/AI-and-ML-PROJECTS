from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..categorizer import parse_mpesa_sms, suggest_category_id
from ..database import get_db
from ..deps import get_current_user
from ..models import Category, Expense, User
from ..schemas import (ExpenseCreatedOut, ExpenseIn, ExpenseOut, ParsedSmsOut, SmsIn)
from ..services import alerts_for_expense, month_bounds, user_categories

router = APIRouter(prefix="/expenses", tags=["expenses"])


def expense_out(e: Expense) -> ExpenseOut:
    return ExpenseOut(
        id=e.id, amount=float(e.amount), description=e.description,
        category_id=e.category_id, category_name=e.category.name if e.category else None,
        payment_method=e.payment_method, mpesa_ref=e.mpesa_ref,
        payment_details=e.payment_details, spent_on=e.spent_on,
    )


def _check_category(db: Session, user: User, category_id: int | None):
    if category_id is None:
        return
    c = db.get(Category, category_id)
    if not c or c.user_id != user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid category")


def _own(db: Session, user: User, expense_id: int) -> Expense:
    e = db.get(Expense, expense_id)
    if not e or e.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expense not found")
    return e


@router.post("", response_model=ExpenseCreatedOut, status_code=201)
def create_expense(data: ExpenseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check_category(db, user, data.category_id)
    category_id, auto = data.category_id, False
    if category_id is None:
        category_id = suggest_category_id(data.description, user_categories(db, user.id))
        auto = True
    e = Expense(user_id=user.id, category_id=category_id, amount=data.amount,
                description=data.description.strip(), payment_method=data.payment_method,
                mpesa_ref=data.mpesa_ref, payment_details=data.payment_details,
                spent_on=data.spent_on)
    db.add(e)
    db.commit()
    db.refresh(e)
    alerts = alerts_for_expense(db, user.id, e.category_id, e.spent_on)
    return ExpenseCreatedOut(expense=expense_out(e), auto_categorized=auto, alerts=alerts)


@router.get("", response_model=list[ExpenseOut])
def list_expenses(
    month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    category_id: int | None = None,
    search: str | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(Expense).where(Expense.user_id == user.id)
    if month:
        start, end = month_bounds(month)
        q = q.where(Expense.spent_on >= start, Expense.spent_on < end)
    if category_id is not None:
        q = q.where(Expense.category_id == category_id)
    if search:
        q = q.where(Expense.description.ilike(f"%{search}%"))
    q = q.order_by(Expense.spent_on.desc(), Expense.id.desc()).offset(skip).limit(limit)
    return [expense_out(e) for e in db.scalars(q)]


@router.post("/parse-sms", response_model=ParsedSmsOut)
def parse_sms(data: SmsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Simulated M-Pesa integration: parse a pasted confirmation SMS (no live API needed)."""
    try:
        parsed = parse_mpesa_sms(data.text)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    cats = user_categories(db, user.id)
    cid = suggest_category_id(parsed["description"], cats)
    name = next((c.name for c in cats if c.id == cid), None)
    return ParsedSmsOut(**parsed, suggested_category_id=cid, suggested_category_name=name)


@router.get("/suggest-category")
def suggest(description: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cats = user_categories(db, user.id)
    cid = suggest_category_id(description, cats)
    return {"category_id": cid, "category_name": next((c.name for c in cats if c.id == cid), None)}


@router.get("/{expense_id}", response_model=ExpenseOut)
def get_expense(expense_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return expense_out(_own(db, user, expense_id))


@router.put("/{expense_id}", response_model=ExpenseCreatedOut)
def update_expense(expense_id: int, data: ExpenseIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    e = _own(db, user, expense_id)
    _check_category(db, user, data.category_id)
    auto = data.category_id is None
    e.category_id = data.category_id or suggest_category_id(data.description, user_categories(db, user.id))
    e.amount, e.description = data.amount, data.description.strip()
    e.payment_method, e.mpesa_ref = data.payment_method, data.mpesa_ref
    e.payment_details, e.spent_on = data.payment_details, data.spent_on
    db.commit()
    db.refresh(e)
    return ExpenseCreatedOut(expense=expense_out(e), auto_categorized=auto,
                             alerts=alerts_for_expense(db, user.id, e.category_id, e.spent_on))


@router.delete("/{expense_id}", status_code=204)
def delete_expense(expense_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, expense_id))
    db.commit()
