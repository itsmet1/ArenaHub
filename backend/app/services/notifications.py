"""Creating notifications for the right people."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Notification,
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Team,
    TeamStatus,
    Tournament,
)


def notify(db: Session, user_id: int, type_: str, message: str, link: str | None = None):
    db.add(Notification(user_id=user_id, type=type_, message=message, link=link))


def notify_team_captains(
    db: Session, teams: list[Team | None], type_: str, message: str, link: str | None = None
):
    seen: set[int] = set()
    for team in teams:
        if team is not None and team.captain_id not in seen:
            seen.add(team.captain_id)
            notify(db, team.captain_id, type_, message, link)


def notify_tournament_registration_managers(
    db: Session,
    tournament: Tournament,
    type_: str,
    message: str,
    link: str | None = None,
) -> None:
    if tournament.owner_organization_id is None:
        if tournament.owner_user_id is None:
            raise ValueError("Individual tournament is missing its owner")
        notify(db, tournament.owner_user_id, type_, message, link)
        return

    organization = db.get(Organization, tournament.owner_organization_id)
    if organization is None or organization.status != OrganizationStatus.active:
        return

    recipient_ids = {organization.owner_user_id}
    recipient_ids.update(
        db.scalars(
            select(OrganizationMember.user_id).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.role.in_(
                    (OrganizationMemberRole.admin, OrganizationMemberRole.manager)
                ),
                OrganizationMember.status == OrganizationMemberStatus.active,
            )
        ).all()
    )
    for user_id in sorted(recipient_ids):
        notify(db, user_id, type_, message, link)


def approved_teams(teams: list[Team]) -> list[Team]:
    return [t for t in teams if t.status == TeamStatus.approved]
