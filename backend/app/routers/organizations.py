import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    User,
)
from ..schemas import OrganizationCreate, OrganizationOut, OrganizationUpdate
from ..security import get_current_user
from .organization_common import (
    can_access_organization,
    get_organization_or_404,
    is_active_organization_admin,
    is_organization_owner,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


def generated_slug(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return base[:100].rstrip("-") or "organization"


def unique_generated_slug(db: Session, name: str) -> str:
    base = generated_slug(name)
    candidate = base
    suffix = 2
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)) is not None:
        ending = f"-{suffix}"
        candidate = f"{base[:100 - len(ending)].rstrip('-')}{ending}"
        suffix += 1
    return candidate


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def create_organization(
    data: OrganizationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    slug = data.slug
    if slug is None:
        slug = unique_generated_slug(db, data.name)
    elif db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "That organization slug is already taken")

    organization = Organization(
        name=data.name.strip(),
        slug=slug,
        description=data.description,
        logo_url=data.logo_url,
        owner_user_id=user.id,
    )
    db.add(organization)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That organization slug is already taken")
    return organization


@router.get("", response_model=list[OrganizationOut])
def list_organizations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    active_membership = Organization.memberships.any(
        and_(
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == OrganizationMemberStatus.active,
        )
    )
    return db.scalars(
        select(Organization)
        .where(
            Organization.status == OrganizationStatus.active,
            or_(Organization.owner_user_id == user.id, active_membership),
        )
        .order_by(Organization.created_at.desc(), Organization.id.desc())
    ).all()


@router.get("/{organization_id}", response_model=OrganizationOut)
def get_organization(
    organization_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_organization_or_404(db, organization_id)
    if organization.status == OrganizationStatus.suspended:
        if user.role != Role.admin:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    elif not can_access_organization(db, user, organization):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    return organization


@router.patch("/{organization_id}", response_model=OrganizationOut)
def update_organization(
    organization_id: int,
    data: OrganizationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_organization_or_404(db, organization_id)
    if organization.status != OrganizationStatus.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    if not (
        is_organization_owner(user, organization)
        or is_active_organization_admin(db, user, organization)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner or an active organization admin can update it")

    changes = data.model_dump(exclude_unset=True)
    if "slug" in changes and db.scalar(
        select(Organization.id).where(
            Organization.slug == changes["slug"],
            Organization.id != organization.id,
        )
    ) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "That organization slug is already taken")

    for field, value in changes.items():
        setattr(organization, field, value.strip() if field == "name" else value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That organization slug is already taken")
    return organization


@router.delete("/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_organization(
    organization_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_organization_or_404(db, organization_id)
    if organization.status != OrganizationStatus.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    if not is_organization_owner(user, organization):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the organization owner can delete it")

    db.delete(organization)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Organization has dependent records and cannot be deleted",
        )
