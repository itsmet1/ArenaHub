import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    User,
    utcnow,
)
from ..schemas import (
    OrganizationCreate,
    OrganizationInvitationOut,
    OrganizationMemberInviteIn,
    OrganizationMemberOut,
    OrganizationMemberRoleUpdate,
    OrganizationOut,
    OrganizationUpdate,
    UserBrief,
)
from ..security import get_current_user
from .organization_common import (
    can_access_organization,
    get_active_organization_or_404,
    get_organization_or_404,
    is_active_organization_admin,
    is_organization_owner,
    has_active_organization_role,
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


def organization_member_out(member: OrganizationMember) -> OrganizationMemberOut:
    return OrganizationMemberOut(
        id=member.id,
        user_id=member.user.id,
        name=member.user.name,
        username=member.user.username,
        email=member.user.email,
        role=member.role,
        status=member.status,
        joined_at=member.joined_at,
    )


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


@router.get("/invitations", response_model=list[OrganizationInvitationOut])
def list_my_organization_invitations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.execute(
        select(OrganizationMember, Organization, User)
        .join(Organization, OrganizationMember.organization_id == Organization.id)
        .outerjoin(User, OrganizationMember.invited_by_user_id == User.id)
        .where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == OrganizationMemberStatus.invited,
            Organization.status == OrganizationStatus.active,
        )
        .order_by(OrganizationMember.created_at.desc(), OrganizationMember.id.desc())
    ).all()
    return [
        OrganizationInvitationOut(
            id=member.id,
            organization_id=organization.id,
            organization_name=organization.name,
            inviter=UserBrief.model_validate(inviter) if inviter is not None else None,
            role=member.role,
            created_at=member.created_at,
        )
        for member, organization, inviter in rows
    ]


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


@router.get(
    "/{organization_id}/members",
    response_model=list[OrganizationMemberOut],
)
def list_organization_members(
    organization_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_active_organization_or_404(db, organization_id)
    if not (
        is_organization_owner(user, organization)
        or has_active_organization_role(
            db,
            user,
            organization,
            (OrganizationMemberRole.admin, OrganizationMemberRole.manager),
        )
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the owner, active organization admins, or active managers can list members",
        )

    rows = db.execute(
        select(OrganizationMember, User)
        .join(User, OrganizationMember.user_id == User.id)
        .where(OrganizationMember.organization_id == organization.id)
        .order_by(OrganizationMember.created_at, OrganizationMember.id)
    ).all()
    return [
        OrganizationMemberOut(
            id=member.id,
            user_id=member_user.id,
            name=member_user.name,
            username=member_user.username,
            email=member_user.email,
            role=member.role,
            status=member.status,
            joined_at=member.joined_at,
        )
        for member, member_user in rows
    ]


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


@router.post(
    "/{organization_id}/members",
    response_model=OrganizationMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def invite_organization_member(
    organization_id: int,
    data: OrganizationMemberInviteIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_active_organization_or_404(db, organization_id)
    if not (
        is_organization_owner(user, organization)
        or is_active_organization_admin(db, user, organization)
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the owner or an active organization admin can invite members",
        )

    invitee = db.scalar(
        select(User).where(func.lower(User.email) == str(data.email).lower())
    )
    if invitee is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if invitee.id == organization.owner_user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The organization owner cannot be invited")
    existing = db.scalar(
        select(OrganizationMember.id).where(
            OrganizationMember.organization_id == organization.id,
            OrganizationMember.user_id == invitee.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This user already has a membership or invitation",
        )

    member = OrganizationMember(
        organization_id=organization.id,
        user_id=invitee.id,
        role=data.role,
        status=OrganizationMemberStatus.invited,
        invited_by_user_id=user.id,
    )
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This user already has a membership or invitation",
        )
    return organization_member_out(member)


@router.post(
    "/invitations/{invitation_id}/accept",
    response_model=OrganizationMemberOut,
)
def accept_organization_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.id == invitation_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    if member.status != OrganizationMemberStatus.invited:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invitation is no longer pending")
    get_active_organization_or_404(db, member.organization_id)

    member.status = OrganizationMemberStatus.active
    member.joined_at = utcnow()
    db.commit()
    return organization_member_out(member)


@router.post(
    "/invitations/{invitation_id}/reject",
    status_code=status.HTTP_204_NO_CONTENT,
)
def reject_organization_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.id == invitation_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    if member.status != OrganizationMemberStatus.invited:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invitation is no longer pending")
    get_active_organization_or_404(db, member.organization_id)

    db.delete(member)
    db.commit()


@router.patch(
    "/{organization_id}/members/{user_id}",
    response_model=OrganizationMemberOut,
)
def update_organization_member_role(
    organization_id: int,
    user_id: int,
    data: OrganizationMemberRoleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_active_organization_or_404(db, organization_id)
    if not is_organization_owner(user, organization):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the organization owner can update member roles")
    if user_id == organization.owner_user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The organization owner has no member role to change")

    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization.id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization member not found")
    if member.status != OrganizationMemberStatus.active:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only active organization memberships can be updated",
        )

    member.role = data.role
    db.commit()
    return organization_member_out(member)


@router.delete(
    "/{organization_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_organization_member(
    organization_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    organization = get_active_organization_or_404(db, organization_id)
    is_owner = is_organization_owner(user, organization)
    if not (is_owner or is_active_organization_admin(db, user, organization)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the owner or an active organization admin can remove members",
        )
    if user_id == organization.owner_user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The organization owner cannot be removed")

    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization.id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization member not found")
    if (
        member.role == OrganizationMemberRole.admin
        and not is_owner
        and member.user_id != user.id
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the organization owner can remove an organization admin",
        )

    db.delete(member)
    db.commit()
