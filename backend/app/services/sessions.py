"""Login sessions: short-lived access tokens renewed by rotating refresh tokens.

The refresh token travels only in an httpOnly cookie scoped to /api/v1/auth, so page scripts can't
read it. Every refresh replaces it with a new one. If a token that was already replaced is presented
again later (a sign it was copied), the whole sign-in ("family") is revoked.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import PasswordResetToken, RefreshToken, User

COOKIE_NAME = "arenahub_refresh"
COOKIE_PATH = "/api/v1/auth"
# Two tabs refreshing at the same moment both present the same token; accept the second one
# instead of treating it as theft.
ROTATION_GRACE = timedelta(seconds=30)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite returns naive values


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _unauthorized(detail: str = "Your session has ended. Please sign in again.") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


# ---------- refresh tokens ----------
def issue_refresh_token(db: Session, user: User, family_id: str | None = None) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=_hash(raw),
        family_id=family_id or secrets.token_hex(16),
        expires_at=_now() + timedelta(days=get_settings().refresh_token_days),
    ))
    return raw


def rotate_refresh_token(db: Session, raw: str | None) -> tuple[User, str]:
    """Validate `raw`, replace it with a new token in the same sign-in, return (user, new token)."""
    if not raw:
        raise _unauthorized("Not signed in")
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw)))
    if row is None or row.revoked_at is not None:  # unknown, or the session was ended
        raise _unauthorized()
    now = _now()
    if row.rotated_at is not None and now - _aware(row.rotated_at) > ROTATION_GRACE:
        revoke_family(db, row.family_id)  # an old, replaced token came back: assume it was copied
        db.commit()
        raise _unauthorized()
    if _aware(row.expires_at) <= now:
        raise _unauthorized()
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    if row.rotated_at is None:
        row.rotated_at = now
    new_raw = issue_refresh_token(db, user, row.family_id)
    db.commit()
    return user, new_raw


def revoke_family(db: Session, family_id: str) -> None:
    db.execute(update(RefreshToken)
               .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=_now()))


def revoke_session(db: Session, raw: str | None) -> None:
    """Sign out the session this cookie belongs to."""
    if not raw:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw)))
    if row is not None:
        revoke_family(db, row.family_id)
        db.commit()


def revoke_all_sessions(db: Session, user_id: int) -> None:
    db.execute(update(RefreshToken)
               .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=_now()))


def set_refresh_cookie(response: Response, raw: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE_NAME, raw,
        max_age=s.refresh_token_days * 24 * 3600,
        httponly=True,
        secure=s.env == "production",  # HTTPS only in production; dev runs on plain http
        samesite="lax",
        path=COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH)


# ---------- password resets ----------
def create_password_reset(db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(
        user_id=user.id,
        token_hash=_hash(raw),
        expires_at=_now() + timedelta(minutes=get_settings().password_reset_minutes),
    ))
    return raw


def consume_password_reset(db: Session, raw: str) -> User:
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash(raw)))
    if row is None or row.used_at is not None or _aware(row.expires_at) <= _now():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "This reset link is invalid or has expired. Request a new one.")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This account can't be reset.")
    # Spend every outstanding link for this account, not just this one: after the password
    # changes, an older reset email must not be able to change it again.
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=_now())
    )
    return user
