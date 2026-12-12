"""Creating notifications for the right people."""
from sqlalchemy.orm import Session

from ..models import Notification, Team, TeamStatus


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


def approved_teams(teams: list[Team]) -> list[Team]:
    return [t for t in teams if t.status == TeamStatus.approved]
