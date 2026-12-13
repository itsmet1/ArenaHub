"""Organization access helpers shared by organization routes."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    User,
)


def get_organization_or_404(db: Session, organization_id: int) -> Organization:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(404, "Organization not found")
    return organization


def get_active_organization_or_404(db: Session, organization_id: int) -> Organization:
    organization = get_organization_or_404(db, organization_id)
    if organization.status != OrganizationStatus.active:
        raise HTTPException(404, "Organization not found")
    return organization


def is_organization_owner(user: User, organization: Organization) -> bool:
    return organization.owner_user_id == user.id


def is_active_organization_member(
    db: Session,
    user: User,
    organization: Organization,
) -> bool:
    return (
        db.scalar(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == OrganizationMemberStatus.active,
            )
        )
        is not None
    )


def is_active_organization_admin(
    db: Session,
    user: User,
    organization: Organization,
) -> bool:
    return has_active_organization_role(
        db,
        user,
        organization,
        (OrganizationMemberRole.admin,),
    )


def has_active_organization_role(
    db: Session,
    user: User,
    organization: Organization,
    roles: tuple[OrganizationMemberRole, ...],
) -> bool:
    return (
        db.scalar(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.role.in_(roles),
                OrganizationMember.status == OrganizationMemberStatus.active,
            )
        )
        is not None
    )


def can_access_organization(
    db: Session,
    user: User,
    organization: Organization,
) -> bool:
    return (
        user.role == Role.admin
        or is_organization_owner(user, organization)
        or is_active_organization_member(db, user, organization)
    )
