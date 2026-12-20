from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Match, MatchStatus, Player, Role, Team, User
from ..schemas import MatchOut, MatchUpdate, MatchWithTournament, ResultIn
from ..security import get_current_user, require_roles
from ..services.fixtures import record_result
from ..services.notifications import notify, notify_team_captains
from .common import (
    TournamentCapability,
    has_tournament_permission,
    require_tournament_permission,
)

router = APIRouter(prefix="/matches", tags=["matches"])


def get_match_or_404(db: Session, match_id: int) -> Match:
    m = db.get(Match, match_id)
    if m is None:
        raise HTTPException(404, "Match not found")
    return m


def label(m: Match) -> str:
    home = m.home_team.name if m.home_team else "TBD"
    away = m.away_team.name if m.away_team else "TBD"
    return f"{home} vs {away}"


@router.get("/player-schedule", response_model=list[MatchWithTournament])
def player_schedule(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.player)),
):
    team_ids = db.scalars(
        select(Player.team_id).where(
            Player.user_id == user.id,
            Player.member_status == "accepted",
        )
    ).all()
    if not team_ids:
        return []
    clone_team_ids = db.scalars(
        select(Team.id).where(Team.source_team_id.in_(team_ids))
    ).all()
    team_ids = list(set(team_ids + clone_team_ids))
    matches = db.scalars(
        select(Match)
        .where(
            (Match.home_team_id.in_(team_ids))
            | (Match.away_team_id.in_(team_ids))
        )
        .order_by(Match.status, Match.round, Match.position)
    ).all()
    return [
        MatchWithTournament(
            **MatchOut.model_validate(match).model_dump(),
            tournament_name=match.tournament.name,
        )
        for match in matches
    ]


@router.get("/assigned", response_model=list[MatchWithTournament])
def assigned_matches(
    db: Session = Depends(get_db), user: User = Depends(require_roles(Role.scorer))
):
    """Matches this scorer is assigned to score."""
    matches = db.scalars(
        select(Match).where(Match.scorer_id == user.id).order_by(Match.status, Match.round)
    ).all()
    return [
        MatchWithTournament(**MatchOut.model_validate(m).model_dump(), tournament_name=m.tournament.name)
        for m in matches
    ]


@router.patch("/{match_id}", response_model=MatchOut)
def update_match(
    match_id: int,
    data: MatchUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Organizer sets the time, venue, and assigned scorer."""
    m = get_match_or_404(db, match_id)
    require_tournament_permission(
        db,
        user,
        m.tournament,
        TournamentCapability.manage_fixtures,
    )
    changes = data.model_dump(exclude_unset=True)
    link = f"/tournaments/{m.tournament_id}"

    if "scorer_id" in changes and changes["scorer_id"] is not None:
        scorer = db.get(User, changes["scorer_id"])
        if scorer is None or scorer.role != Role.scorer or not scorer.is_active:
            raise HTTPException(400, "That user is not an active scorer")
        if scorer.id != m.scorer_id:
            notify(db, scorer.id, "scorer_assigned",
                   f"You're assigned to score {label(m)} ({m.tournament.name}).", "/scorer")

    time_changed = "scheduled_at" in changes and changes["scheduled_at"] != m.scheduled_at
    for field, value in changes.items():
        setattr(m, field, value)

    if time_changed and m.scheduled_at:
        notify_team_captains(db, [m.home_team, m.away_team], "time_changed",
                             f"{label(m)} is now scheduled for {m.scheduled_at}.", link)
    db.commit()
    return m


@router.post("/{match_id}/result", response_model=MatchOut)
def enter_result(
    match_id: int,
    data: ResultIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Only the assigned scorer or a user with score-override permission can enter a result."""
    m = get_match_or_404(db, match_id)
    can_override_score = has_tournament_permission(
        db,
        user,
        m.tournament,
        TournamentCapability.override_scores,
    )
    is_assigned_scorer = user.role == Role.scorer and m.scorer_id == user.id
    if not can_override_score and not is_assigned_scorer:
        raise HTTPException(403, "You're not assigned to this match")
    was_completed = m.status == MatchStatus.completed
    if was_completed and not can_override_score:
        raise HTTPException(403, "Only a tournament score manager can correct a result")

    record_result(db, m, data.home_score, data.away_score, data.winner_team_id)

    verb = "corrected" if was_completed else "available"
    notify_team_captains(
        db, [m.home_team, m.away_team], "result_available",
        f"Result {verb}: {m.home_team.name} {m.home_score}–{m.away_score} {m.away_team.name} "
        f"({m.tournament.name}).",
        f"/tournaments/{m.tournament_id}",
    )
    db.commit()
    db.refresh(m)
    return m
