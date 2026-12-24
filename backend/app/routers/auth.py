from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Role, User
from ..schemas import ForgotPasswordIn, LoginIn, RegisterIn, ResetPasswordIn, TokenOut, UserOut
from ..security import create_access_token, get_current_user, hash_password, verify_password
from ..services.mailer import send_password_reset
from ..services.rate_limit import (
    client_key,
    login_failures_per_account,
    login_failures_per_client,
    raise_if_blocked,
    reset_requests_per_client,
    reset_requests_per_email,
    signups_per_client,
)
from ..services.sessions import (
    COOKIE_NAME,
    clear_refresh_cookie,
    consume_password_reset,
    create_password_reset,
    issue_refresh_token,
    revoke_all_sessions,
    revoke_session,
    rotate_refresh_token,
    set_refresh_cookie,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def start_session(db: Session, user: User, response: Response) -> TokenOut:
    """Access token in the body (short-lived), refresh token in an httpOnly cookie."""
    set_refresh_cookie(response, issue_refresh_token(db, user))
    db.commit()
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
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
    db.flush()
    signups_per_client.hit(client)
    return start_session(db, user, response)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower()
    client = client_key(request)
    # Per-client first: a client that is already blocked is turned away before anything about the
    # account it named is looked up or remembered.
    raise_if_blocked(login_failures_per_client, client, "failed sign-in attempts from this network")
    raise_if_blocked(login_failures_per_account, email, "failed sign-in attempts for this account")
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(data.password, user.password_hash):
        login_failures_per_account.hit(email)
        login_failures_per_client.hit(client)
        raise HTTPException(401, "Wrong email or password")
    login_failures_per_account.reset(email)
    if not user.is_active:
        raise HTTPException(403, "This account is disabled")
    return start_session(db, user, response)


@router.post("/refresh", response_model=TokenOut)
def refresh(
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
):
    """Swap the refresh cookie for a new one plus a fresh access token."""
    try:
        user, new_raw = rotate_refresh_token(db, refresh_token)
    except HTTPException:
        clear_refresh_cookie(response)
        raise
    set_refresh_cookie(response, new_raw)
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
):
    revoke_session(db, refresh_token)
    clear_refresh_cookie(response)
    response.status_code = 204
    return None


@router.post("/forgot-password", status_code=202)
def forgot_password(
    data: ForgotPasswordIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    """Always answers the same way, so it can't be used to find out who has an account."""
    s = get_settings()
    email = data.email.lower()
    client = client_key(request)
    raise_if_blocked(reset_requests_per_client, client, "password reset requests from this network")
    reset_requests_per_client.hit(client)
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active and reset_requests_per_email.retry_after(email) is None:
        reset_requests_per_email.hit(email)
        raw = create_password_reset(db, user)
        db.commit()
        link = f"{s.app_base_url.rstrip('/')}/reset-password?token={raw}"
        background.add_task(send_password_reset, user.email, user.name, link, s.password_reset_minutes)
    return {"detail": "If an account uses that email, a reset link is on its way."}


@router.post("/reset-password", status_code=204)
def reset_password(data: ResetPasswordIn, response: Response, db: Session = Depends(get_db)):
    user = consume_password_reset(db, data.token)
    user.password_hash = hash_password(data.password)
    revoke_all_sessions(db, user.id)  # sign out everywhere, including whoever knew the old password
    db.commit()
    clear_refresh_cookie(response)
    response.status_code = 204
    return None


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
