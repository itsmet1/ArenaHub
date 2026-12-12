"""Small helpers shared by the routers."""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Role, TeamStatus, Tournament, User
from ..schemas import TournamentOut


def get_tournament_or_404(db: Session, tournament_id: int) -> Tournament:
    t = db.get(Tournament, tournament_id)
    if t is None:
        raise HTTPException(404, "Tournament not found")
    return t


def is_owner(user: User | None, tournament: Tournament | None) -> bool:
    """The organizer who created the tournament, or any admin."""
    return tournament is not None and user is not None and (
        user.role == Role.admin or user.id == tournament.organizer_id
    )


def require_owner(user: User, tournament: Tournament) -> None:
    if not is_owner(user, tournament):
        raise HTTPException(403, "Only this tournament's organizer can do this")


def tournament_out(t: Tournament) -> TournamentOut:
    out = TournamentOut.model_validate(t)
    out.approved_teams = sum(1 for team in t.teams if team.status == TeamStatus.approved)
    out.pending_teams = sum(1 for team in t.teams if team.status == TeamStatus.pending)
    return out
