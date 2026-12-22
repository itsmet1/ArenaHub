from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Match, MatchStatus, Player, Role, Team, User
from ..schemas import (
    ClockIn, ConfirmIn, EventIn, EventOut, MatchLive, MatchOut, MatchUpdate, MatchWithTournament, ResultIn,
    RosterPlayer,
)
from ..security import get_current_user, get_optional_user, require_roles
from ..services.audit import audit, changed, result_of, score_text, teams_of
from ..services.cricket import record_cricket_result, result_text
from ..services.fixtures import record_result
from ..services.match_times import describe_kickoff, same_kickoff
from ..services.moderation import can_view, is_public
from ..services import scoring
from ..services.notifications import (
    announce_champion, current_champion, notify, notify_audience, notify_team_captains,
)
from ..services.sports import is_cricket
from .common import is_owner, require_owner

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
        if is_public(match.tournament)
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
        if m.tournament.hidden_at is None  # hidden: back when an admin unhides it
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
    require_owner(user, m.tournament)
    changes = data.model_dump(exclude_unset=True)
    link = f"/tournaments/{m.tournament_id}"

    if "scorer_id" in changes and changes["scorer_id"] is not None:
        scorer = db.get(User, changes["scorer_id"])
        if scorer is None or scorer.role != Role.scorer:
            raise HTTPException(400, "That user is not a scorer")
        if scorer.id != m.scorer_id and m.tournament.hidden_at is None:
            notify(db, scorer.id, "scorer_assigned",
                   f"You're assigned to score {label(m)} ({m.tournament.name}).", "/scorer")

    time_changed = "scheduled_at" in changes and not same_kickoff(changes["scheduled_at"], m.scheduled_at)
    before, after = changed(m, changes)
    if "scheduled_at" in after and not time_changed:  # the same moment, written another way
        before.pop("scheduled_at")
        after.pop("scheduled_at")
    if after:
        audit(db, user, "match.updated", f"{teams_of(m)} ({m.tournament.name}): changed {', '.join(after)}",
              entity="match", entity_id=m.id, tournament=m.tournament_id, before=before, after=after)
    for field, value in changes.items():
        setattr(m, field, value)

    if time_changed and m.scheduled_at:
        notify_audience(db, m.tournament, [m.home_team, m.away_team], "time_changed",
                        f"{label(m)} ({m.tournament.name}) is now scheduled for "
                        f"{describe_kickoff(m.scheduled_at)}.", link)
    db.commit()
    return m


def announce_result(db: Session, m: Match, corrected: bool) -> None:
    verb = "corrected" if corrected else "available"
    text = result_text(m) if is_cricket(m.tournament.sport) else None
    if text:
        summary = f"{m.home_team.name} v {m.away_team.name}: {text}"
    else:
        summary = f"{m.home_team.name} {m.home_score}–{m.away_score} {m.away_team.name}"
    notify_audience(
        db, m.tournament, [m.home_team, m.away_team], "result_available",
        f"Result {verb}: {summary} ({m.tournament.name}).",
        f"/tournaments/{m.tournament_id}",
    )


@router.post("/{match_id}/result", response_model=MatchOut)
def enter_result(
    match_id: int,
    data: ResultIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Only the assigned scorer (or the tournament's organizer) can enter a result."""
    m = get_match_or_404(db, match_id)
    if not scoring.may_score(user, m):
        raise HTTPException(403, "You're not assigned to this match")
    if m.status in (MatchStatus.live, MatchStatus.finished):
        raise HTTPException(409, "This match is being scored live. Finish it and confirm the result instead.")
    was_completed = m.status == MatchStatus.completed
    champion_before = current_champion(m.tournament)
    result_before = result_of(m)

    if is_cricket(m.tournament.sport):
        record_cricket_result(db, m, data)
    else:
        if data.no_result:
            raise HTTPException(400, "Only cricket matches can end with no result")
        record_result(db, m, data.home_score, data.away_score, data.winner_team_id)

    announce_result(db, m, corrected=was_completed)
    announce_champion(db, m.tournament, champion_before)
    log_result(db, user, m, result_before, "match.result_corrected" if was_completed else "match.result_entered")
    db.commit()
    db.refresh(m)
    return m


def log_result(db: Session, user: User, m: Match, before: dict, action: str) -> None:
    after = result_of(m)
    verb = {"match.result_corrected": "corrected", "match.result_entered": "entered",
            "match.result_confirmed": "confirmed"}[action]
    change = f"{score_text(before)} → {score_text(after)}" if action == "match.result_corrected" else score_text(after)
    audit(db, user, action, f"{teams_of(m)} ({m.tournament.name}): result {verb}, {change}",
          entity="match", entity_id=m.id, tournament=m.tournament_id, before=before, after=after)


# ---------- Live scoring ----------
def live_view(m: Match, user: User | None, response: Response | None = None) -> MatchLive:
    rules = scoring.rules_of(m)
    base = MatchOut.model_validate(m).model_dump()
    can_score = scoring.may_score(user, m)

    def roster(team: Team | None) -> list[RosterPlayer]:
        if not can_score or team is None:
            return []
        members = [p for p in team.players if p.member_status == "accepted"]
        return [RosterPlayer.model_validate(p) for p in sorted(members, key=lambda p: (p.jersey_number is None, p.jersey_number or 0, p.name))]

    if response is not None:
        response.headers["ETag"] = f'"{m.version}"'
    return MatchLive(
        **base,
        version=m.version,
        period=m.period,
        clock_seconds=scoring.clock_now(m),
        clock_running=m.clock_started_at is not None,
        started_at=m.started_at,
        finished_at=m.finished_at,
        tournament_name=m.tournament.name,
        tournament_format=m.tournament.format,
        sport=m.tournament.sport,
        rules=rules.describe() if rules else None,
        events=[EventOut.model_validate(e) for e in m.events],
        can_score=can_score,
        can_confirm=is_owner(user, m.tournament),
        home_players=roster(m.home_team),
        away_players=roster(m.away_team),
    )


@router.get("/{match_id}", response_model=MatchLive)
def read_match(match_id: int, response: Response, db: Session = Depends(get_db),
               user: User | None = Depends(get_optional_user)):
    """Public: the score, clock and timeline (voided events are included, marked `voided`)."""
    m = get_match_or_404(db, match_id)
    if not can_view(user, m.tournament):
        raise HTTPException(404, "Match not found")
    return live_view(m, user, response)


def scored_match(db: Session, match_id: int, user: User, if_match: str | None) -> Match:
    m = scoring.lock_match(db, match_id)
    scoring.require_scorer(user, m)
    scoring.check_version(m, if_match)
    return m


@router.post("/{match_id}/start", response_model=MatchLive)
def start_match(match_id: int, response: Response, db: Session = Depends(get_db),
                user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    """Go live (or reopen a finished match to fix its events)."""
    m = scored_match(db, match_id, user, if_match)
    kicking_off = m.status == MatchStatus.scheduled  # not when reopening a finished match
    scoring.start(m)
    if kicking_off:
        notify_audience(db, m.tournament, [m.home_team, m.away_team], "match_live",
                        f"Live now: {label(m)} ({m.tournament.name}).", f"/matches/{m.id}")
    db.commit()
    return live_view(m, user, response)


@router.post("/{match_id}/events", response_model=MatchLive)
def add_event(match_id: int, data: EventIn, response: Response, db: Session = Depends(get_db),
              user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    m = scored_match(db, match_id, user, if_match)
    _, created = scoring.add_event(db, m, user, **data.model_dump())
    db.commit()
    response.status_code = 201 if created else 200
    return live_view(m, user, response)


@router.post("/{match_id}/events/{event_id}/undo", response_model=MatchLive)
def undo_event(match_id: int, event_id: int, response: Response, db: Session = Depends(get_db),
               user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    m = scored_match(db, match_id, user, if_match)
    scoring.undo(m, event_id, user)
    db.commit()
    return live_view(m, user, response)


@router.post("/{match_id}/clock", response_model=MatchLive)
def match_clock(match_id: int, data: ClockIn, response: Response, db: Session = Depends(get_db),
                user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    m = scored_match(db, match_id, user, if_match)
    scoring.set_clock(m, data.action, data.seconds)
    db.commit()
    return live_view(m, user, response)


@router.post("/{match_id}/finish", response_model=MatchLive)
def finish_match(match_id: int, response: Response, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    """The scorer is done; the result waits for the organizer."""
    m = scored_match(db, match_id, user, if_match)
    scoring.finish(m)
    score = f"{m.home_team.name} {m.home_score}–{m.away_score} {m.away_team.name}"
    link = f"/matches/{m.id}"
    notify_team_captains(db, [m.home_team, m.away_team], "match_finished",
                         f"Full time: {score} ({m.tournament.name}). The result is waiting for the organizer.", link)
    if m.tournament.organizer_id != user.id:
        notify(db, m.tournament.organizer_id, "match_finished",
               f"{score} has finished. Review and confirm the result.", link)
    db.commit()
    return live_view(m, user, response)


@router.post("/{match_id}/confirm", response_model=MatchLive)
def confirm_match(match_id: int, response: Response, data: ConfirmIn | None = None, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user), if_match: str | None = Header(default=None)):
    """Organizer only: make the scored result official (bracket, standings, champion, notices)."""
    m = scoring.lock_match(db, match_id)
    require_owner(user, m.tournament)
    scoring.check_version(m, if_match)
    if m.status != MatchStatus.finished:
        raise HTTPException(409, "Only a finished match can be confirmed")
    champion_before = current_champion(m.tournament)
    result_before = result_of(m)
    if data and data.no_result:
        if not is_cricket(m.tournament.sport):
            raise HTTPException(400, "Only cricket matches can end with no result")
        record_cricket_result(db, m, ResultIn(no_result=True))
    else:
        record_result(db, m, m.home_score or 0, m.away_score or 0, data.winner_team_id if data else None)
    m.version += 1
    announce_result(db, m, corrected=False)
    announce_champion(db, m.tournament, champion_before)
    log_result(db, user, m, result_before, "match.result_confirmed")
    db.commit()
    db.refresh(m)
    return live_view(m, user, response)
