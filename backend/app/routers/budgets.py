from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Budget, Category, User
from ..schemas import BudgetIn, BudgetStatusOut
from ..services import budget_status, budget_statuses, month_key
from datetime import date

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("", response_model=list[BudgetStatusOut])
def list_budgets(
    month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return budget_statuses(db, user.id, month or month_key(date.today()))


@router.put("", response_model=BudgetStatusOut)
def upsert_budget(data: BudgetIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.category_id is not None:
        c = db.get(Category, data.category_id)
        if not c or c.user_id != user.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid category")
    # NULL-safe lookup (a UNIQUE constraint does not de-duplicate NULL category_id)
    cond = Budget.category_id.is_(None) if data.category_id is None else Budget.category_id == data.category_id
    b = db.scalar(select(Budget).where(Budget.user_id == user.id, Budget.month == data.month, cond))
    if b:
        b.limit_amount = data.limit_amount
    else:
        b = Budget(user_id=user.id, category_id=data.category_id, month=data.month,
                   limit_amount=data.limit_amount)
        db.add(b)
    db.commit()
    db.refresh(b)
    return budget_status(db, b)


@router.delete("/{budget_id}", status_code=204)
def delete_budget(budget_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.get(Budget, budget_id)
    if not b or b.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Budget not found")
    db.delete(b)
    db.commit()
