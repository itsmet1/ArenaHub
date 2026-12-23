"""Live scoring: starting, scoring, undoing, timing and finishing a match.

The score is never edited directly: it is recomputed from the match's events that aren't voided,
so undo can't leave it out of step. Every change bumps `match.version`; a request that sends
`If-Match: <version>` is refused with 409 when the match has changed since (another scorer, or
another tab). Adding an event doesn't need If-Match: events only append, and a device-supplied
`client_id` makes re-sending the same event after a dropped connection harmless.

Callers commit; these functions only change the session.
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Match, MatchEvent, MatchStatus, Player, Role, TournamentStatus, User
from . import cricket
from .moderation import can_view
from .sports import CRICKET, PERIOD, SportRules, rules_for


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite returns naive values


def rules_of(m: Match) -> Optional[SportRules]:
    return rules_for(m.tournament.sport, m.tournament.category)


def may_score(user: Optional[User], m: Match) -> bool:
    """The match's assigned scorer, or the tournament's organizer (or an admin)."""
    if user is None:
        return False
    if user.role == Role.admin or user.id == m.tournament.organizer_id:
        return True
    # A hidden tournament's scorers lose access until an admin unhides it.
    return user.role == Role.scorer and m.scorer_id == user.id and m.tournament.hidden_at is None


def require_scorer(user: User, m: Match) -> None:
    if not can_view(user, m.tournament):  # a draft's or hidden tournament's match doesn't exist
        raise HTTPException(404, "Match not found")
    if not may_score(user, m):
        raise HTTPException(403, "You're not assigned to score this match")


def lock_match(db: Session, match_id: int) -> Match:
    """Load a match for changing it. On PostgreSQL the row is locked until commit, so two scorers
    adding events at the same moment get consecutive numbers instead of a clash."""
    m = db.scalar(select(Match).where(Match.id == match_id).with_for_update().execution_options(populate_existing=True))
    if m is None:
        raise HTTPException(404, "Match not found")
    return m


def check_version(m: Match, if_match: Optional[str]) -> None:
    if if_match is None:
        return
    try:
        expected = int(if_match.strip().strip('"').removeprefix("W/").strip('"'))
    except ValueError:
        raise HTTPException(400, "If-Match must be the match version, e.g. 7") from None
    if expected != m.version:
        raise HTTPException(409, "This match was changed on another device. Refresh to see the latest.",
                            headers={"ETag": f'"{m.version}"'})


def clock_now(m: Match, at: Optional[datetime] = None) -> int:
    """Seconds on the match clock right now."""
    seconds = m.clock_seconds
    if m.clock_started_at is not None:
        seconds += max(0, int(((at or _now()) - _aware(m.clock_started_at)).total_seconds()))
    return seconds


def _require_live(m: Match) -> None:
    if m.status != MatchStatus.live:
        raise HTTPException(409, "The match isn't live. Start it first.")


def _side(m: Match, team_id: Optional[int]) -> Optional[str]:
    if team_id is None:
        return None
    if team_id == m.home_team_id:
        return "home"
    if team_id == m.away_team_id:
        return "away"
    raise HTTPException(400, "That team isn't playing in this match")


def recompute(m: Match, rules: SportRules) -> None:
    live = [e for e in m.events if e.voided_at is None]
    m.home_score, m.away_score = rules.score((e.kind, _side(m, e.team_id), e.value) for e in live)
    periods = [e.period for e in live if e.kind == PERIOD]
    m.period = periods[-1] if periods else None
    if rules.key == CRICKET:
        cricket.recompute_live(m, rules)


def _bump(m: Match) -> None:
    m.version += 1


def start(m: Match) -> None:
    """scheduled → live, or reopen a finished match to fix its events."""
    rules = rules_of(m)
    if rules is None:
        raise HTTPException(400, f"Live scoring isn't available for {m.tournament.sport} yet. Enter the result instead.")
    if m.is_bye:
        raise HTTPException(400, "A bye isn't played")
    if m.home_team_id is None or m.away_team_id is None:
        raise HTTPException(400, "Both teams must be known before the match starts")
    if m.tournament.status == TournamentStatus.completed:
        raise HTTPException(409, "This tournament is finished")
    if m.status == MatchStatus.live:
        raise HTTPException(409, "The match is already live")
    if m.status == MatchStatus.completed:
        raise HTTPException(409, "The result is already confirmed. The organizer can correct it with the result form.")
    m.status = MatchStatus.live
    m.started_at = m.started_at or _now()
    m.finished_at = None
    recompute(m, rules)
    _bump(m)


def add_event(db: Session, m: Match, user: User, *, kind: str, team_id: Optional[int],
              player_id: Optional[int], value: int, minute: Optional[int], period: Optional[str],
              client_id: Optional[str]) -> tuple[MatchEvent, bool]:
    """Record an event. Returns (event, created); created is False for a re-sent client_id."""
    if client_id:
        existing = next((e for e in m.events if e.client_id == client_id), None)
        if existing is not None:
            return existing, False
    _require_live(m)
    rules = rules_of(m)
    side = _side(m, team_id)
    period = period.strip() if period else None
    try:
        rules.validate(kind, side, value, period, has_player=player_id is not None)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None

    if rules.key == CRICKET:
        # Cricket's "minute" is the innings' legal balls once this one is bowled (111 = 18.3 overs).
        minute = cricket.check_delivery(m, rules, kind, side)

    player_name = None
    if player_id is not None:
        player = db.get(Player, player_id)
        if player is None or player.team_id != team_id:
            raise HTTPException(400, "That player isn't in the chosen team")
        player_name = player.name

    if minute is None and rules.uses_clock and (m.clock_started_at is not None or m.clock_seconds):
        minute = clock_now(m) // 60 + 1  # football convention: the 1st minute is 0:00–0:59
    seq = max((e.seq for e in m.events), default=0) + 1  # voided events keep their numbers
    event = MatchEvent(
        seq=seq, kind=kind, team_id=team_id, player_id=player_id, player_name=player_name,
        value=value if rules.all_kinds[kind].scores else 1, minute=minute,
        period=period if kind == PERIOD else m.period, client_id=client_id or None, created_by_id=user.id,
    )
    m.events.append(event)
    recompute(m, rules)
    _bump(m)
    return event, True


def undo(m: Match, event_id: int, user: User) -> MatchEvent:
    _require_live(m)
    event = next((e for e in m.events if e.id == event_id), None)
    if event is None:
        raise HTTPException(404, "Event not found in this match")
    if event.voided_at is not None:
        raise HTTPException(409, "That event was already undone")
    event.voided_at = _now()
    event.voided_by_id = user.id
    recompute(m, rules_of(m))
    _bump(m)
    return event


def set_clock(m: Match, action: str, seconds: Optional[int]) -> None:
    _require_live(m)
    if not rules_of(m).uses_clock:
        raise HTTPException(400, "This game doesn't use a match clock")
    now = _now()
    if action == "start":
        if m.clock_started_at is None:
            m.clock_started_at = now
    elif action == "stop":
        m.clock_seconds = clock_now(m, now)
        m.clock_started_at = None
    elif action == "set":
        if seconds is None:
            raise HTTPException(400, "Give the clock's new time in seconds")
        m.clock_seconds = seconds
        if m.clock_started_at is not None:
            m.clock_started_at = now
    _bump(m)


def finish(m: Match) -> None:
    """live → finished: the scorer is done; the result waits for the organizer to confirm."""
    _require_live(m)
    m.clock_seconds = clock_now(m)
    m.clock_started_at = None
    m.status = MatchStatus.finished
    m.finished_at = _now()
    _bump(m)
