from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Category, Expense, User
from ..schemas import CategoryIn, CategoryOut
from ..services import user_categories

router = APIRouter(prefix="/categories", tags=["categories"])


def _own(db: Session, user: User, category_id: int) -> Category:
    c = db.get(Category, category_id)
    if not c or c.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return c


@router.get("", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_categories(db, user.id)


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = Category(user_id=user.id, name=data.name.strip(), keywords=data.keywords.lower(), is_default=False)
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    return c


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, data: CategoryIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    c = _own(db, user, category_id)
    c.name, c.keywords = data.name.strip(), data.keywords.lower()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    return c


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _own(db, user, category_id)
    if c.is_default:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Default categories cannot be deleted")
    in_use = db.scalar(select(func.count()).select_from(Expense).where(Expense.category_id == c.id))
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Category is used by {in_use} expense(s)")
    db.delete(c)
    db.commit()
