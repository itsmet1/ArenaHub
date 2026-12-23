"""Small helpers shared by the routers."""
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Role, TeamStatus, Tournament, TournamentFollow, User
from ..schemas import TournamentOut
from ..services.moderation import can_view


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
        # A draft or hidden tournament must look the same as one that doesn't exist.
        if not can_view(user, tournament):
            raise HTTPException(404, "Tournament not found")
        raise HTTPException(403, "Only this tournament's organizer can do this")


def tournament_outs(db: Session, user: User | None, tournaments: list[Tournament]) -> list[TournamentOut]:
    """Tournaments as the API shows them, with follower counts read in two queries for the lot."""
    ids = [t.id for t in tournaments]
    followers: dict[int, int] = {}
    followed: set[int] = set()
    if ids:
        followers = dict(db.execute(
            select(TournamentFollow.tournament_id, func.count())
            .where(TournamentFollow.tournament_id.in_(ids))
            .group_by(TournamentFollow.tournament_id)
        ).all())
        if user is not None:
            followed = set(db.scalars(
                select(TournamentFollow.tournament_id)
                .where(TournamentFollow.user_id == user.id, TournamentFollow.tournament_id.in_(ids))
            ))
    outs = []
    for t in tournaments:
        out = TournamentOut.model_validate(t)
        out.approved_teams = sum(1 for team in t.teams if team.status == TeamStatus.approved)
        out.pending_teams = sum(1 for team in t.teams if team.status == TeamStatus.pending)
        out.followers = followers.get(t.id, 0)
        out.following = t.id in followed
        outs.append(out)
    return outs


def tournament_out(db: Session, user: User | None, t: Tournament) -> TournamentOut:
    return tournament_outs(db, user, [t])[0]
