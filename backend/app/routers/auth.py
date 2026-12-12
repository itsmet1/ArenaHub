from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Role, User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, get_current_user, hash_password, verify_password
from ..services.rate_limit import (
    client_key,
    login_failures_per_account,
    login_failures_per_client,
    raise_if_blocked,
    signups_per_client,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    client = client_key(request)
    raise_if_blocked(signups_per_client, client, "sign-ups from this network")
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    username = data.username.strip()
    if not username.replace("_", "").replace("-", "").replace(".", "").isalnum():
        raise HTTPException(422, "Username may only contain letters, numbers, dots, underscores, and hyphens")
    if db.scalar(select(User).where(func.lower(User.username) == username.lower())):
        raise HTTPException(409, "That username is already taken")
    user = User(
        name=data.name.strip(),
        username=username,
        email=email,
        password_hash=hash_password(data.password),
        role=Role(data.role),
    )
    db.add(user)
    db.commit()
    signups_per_client.hit(client)
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = data.email.lower()
    client = client_key(request)
    raise_if_blocked(login_failures_per_account, email, "failed sign-in attempts for this account")
    raise_if_blocked(login_failures_per_client, client, "failed sign-in attempts from this network")
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(data.password, user.password_hash):
        login_failures_per_account.hit(email)
        login_failures_per_client.hit(client)
        raise HTTPException(401, "Wrong email or password")
    login_failures_per_account.reset(email)
    if not user.is_active:
        raise HTTPException(403, "This account is disabled")
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
