"""Small helpers shared by the routers."""
from enum import Enum

from fastapi import HTTPException
from sqlalchemy.orm import Session, object_session

from ..models import (
    Organization,
    OrganizationMemberRole,
    OrganizationStatus,
    Role,
    TeamStatus,
    Tournament,
    User,
)
from ..schemas import TournamentOut
from .organization_common import has_active_organization_role, is_organization_owner


class TournamentCapability(str, Enum):
    manage_settings = "manage_settings"
    manage_registrations = "manage_registrations"
    manage_fixtures = "manage_fixtures"
    view_management = "view_management"
    override_scores = "override_scores"


_ORGANIZATION_ROLE_CAPABILITIES = {
    TournamentCapability.manage_settings: (OrganizationMemberRole.admin,),
    TournamentCapability.manage_registrations: (
        OrganizationMemberRole.admin,
        OrganizationMemberRole.manager,
    ),
    TournamentCapability.manage_fixtures: (OrganizationMemberRole.admin,),
    TournamentCapability.view_management: (
        OrganizationMemberRole.admin,
        OrganizationMemberRole.manager,
        OrganizationMemberRole.staff,
    ),
    TournamentCapability.override_scores: (OrganizationMemberRole.admin,),
}


def get_tournament_or_404(db: Session, tournament_id: int) -> Tournament:
    t = db.get(Tournament, tournament_id)
    if t is None:
        raise HTTPException(404, "Tournament not found")
    return t


def has_tournament_permission(
    db: Session | None,
    user: User | None,
    tournament: Tournament | None,
    capability: TournamentCapability,
) -> bool:
    if user is None or tournament is None:
        return False
    if user.role == Role.admin or tournament.owner_user_id == user.id:
        return True
    if tournament.owner_organization_id is None or db is None:
        return False

    organization = db.get(Organization, tournament.owner_organization_id)
    if organization is None or organization.status != OrganizationStatus.active:
        return False
    if is_organization_owner(user, organization):
        return True

    roles = _ORGANIZATION_ROLE_CAPABILITIES[capability]
    return bool(roles) and has_active_organization_role(
        db,
        user,
        organization,
        roles,
    )


def is_owner(
    user: User | None,
    tournament: Tournament | None,
    db: Session | None = None,
) -> bool:
    """True for an individual/org owner, an active organization admin, or a platform admin."""
    if db is None and tournament is not None:
        db = object_session(tournament)
    return has_tournament_permission(
        db,
        user,
        tournament,
        TournamentCapability.manage_settings,
    )


def require_owner(
    user: User,
    tournament: Tournament,
    db: Session | None = None,
) -> None:
    if db is None:
        db = object_session(tournament)
    require_tournament_permission(
        db,
        user,
        tournament,
        TournamentCapability.manage_settings,
    )


def require_tournament_permission(
    db: Session | None,
    user: User | None,
    tournament: Tournament | None,
    capability: TournamentCapability,
) -> None:
    if not has_tournament_permission(db, user, tournament, capability):
        raise HTTPException(403, "Only this tournament's organizer can do this")


def tournament_out(t: Tournament) -> TournamentOut:
    out = TournamentOut.model_validate(t)
    out.approved_teams = sum(1 for team in t.teams if team.status == TeamStatus.approved)
    out.pending_teams = sum(1 for team in t.teams if team.status == TeamStatus.pending)
    return out
