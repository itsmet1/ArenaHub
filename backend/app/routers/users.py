from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Role, User
from ..schemas import RoleUpdate, UserBrief, UserOut
from ..security import require_roles
from ..services.audit import audit
from ..services.notifications import notify

router = APIRouter(prefix="/users", tags=["users"])


# Public-profile fields only: captains search by username prefix, so returning emails here
# would let any captain harvest every user's email address.
@router.get("/lookup", response_model=list[UserBrief])
def lookup_users(
    username: str,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.captain)),
):
    if len(username.strip()) < 2:
        raise HTTPException(422, "Enter at least 2 characters")
    prefix = username.strip().lower()
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), func.lower(User.username).startswith(prefix))
        .order_by(User.username)
        .limit(10)
    ).all()
    return users


@router.get("", response_model=list[UserOut])
def list_users(
    role: Role | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.organizer)),
):
    # Organizers may only look up scorers (to assign them to matches)
    if current.role == Role.organizer and role != Role.scorer:
        raise HTTPException(403, "Organizers can only list scorers")
    query = select(User).order_by(User.created_at)
    if role:
        query = query.where(User.role == role)
    return db.scalars(query).all()


@router.patch("/{user_id}/role", response_model=UserOut)
def change_role(
    user_id: int,
    data: RoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user.id == admin.id and data.role != Role.admin:
        raise HTTPException(400, "You can't remove your own admin role")
    if user.role != data.role:
        audit(db, admin, "user.role_changed", f"{user.name} (@{user.username}): {user.role.value} → {data.role.value}",
              entity="user", entity_id=user.id, before={"role": user.role}, after={"role": data.role})
    user.role = data.role
    notify(db, user.id, "role_changed", f"Your role is now {data.role.value}.")
    db.commit()
    return user


@router.patch("/{user_id}/active", response_model=UserOut)
def set_active(
    user_id: int,
    active: bool,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(400, "You can't disable yourself")
    if user.is_active != active:
        audit(db, admin, "user.enabled" if active else "user.disabled",
              f"{'Enabled' if active else 'Disabled'} {user.name} (@{user.username})",
              entity="user", entity_id=user.id, before={"is_active": user.is_active}, after={"is_active": active})
    user.is_active = active
    db.commit()
    return user
