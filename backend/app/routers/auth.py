import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..categorizer import seed_categories
from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..firebase_auth import verify_id_token
from ..schemas import FirebaseSignInIn, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/firebase", response_model=TokenOut)
def firebase_sign_in(data: FirebaseSignInIn, db: Session = Depends(get_db)):
    try:
        decoded = verify_id_token(data.id_token)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Firebase ID token") from exc

    email = (decoded.get("email") or "").lower()
    if not email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Firebase account has no email address")
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        name = decoded.get("name") or email.split("@", 1)[0]
        user = User(full_name=name[:120], email=email, password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(user)
        db.flush()
        seed_categories(db, user.id)
        db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=user)


@router.post("/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    user = User(full_name=data.full_name.strip(), email=email, password_hash=hash_password(data.password))
    db.add(user)
    db.flush()
    seed_categories(db, user.id)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=user)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenOut(access_token=create_access_token(user.id), user=user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
