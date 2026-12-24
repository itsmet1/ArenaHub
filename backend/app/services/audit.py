"""The audit log: who changed what, and what it was before.

`audit()` adds an entry to the session, so it is saved by the same commit as the change it
describes; a change that fails (or is refused) leaves no entry.
"""
import enum
from datetime import datetime
from typing import Any, Iterable

from sqlalchemy.orm import Session

from ..models import AuditEntry, Match, Tournament, User


def plain(value: Any) -> Any:
    """A value as JSON can hold it."""
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def audit(
    db: Session,
    actor: User | None,
    action: str,
    summary: str,
    *,
    entity: str,
    entity_id: int | None,
    tournament: Tournament | int | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> AuditEntry:
    tournament_id = tournament.id if isinstance(tournament, Tournament) else tournament
    entry = AuditEntry(
        actor_id=actor.id if actor else None, action=action, entity=entity, entity_id=entity_id,
        tournament_id=tournament_id, summary=summary,
        before=plain(before) if before is not None else None,
        after=plain(after) if after is not None else None,
    )
    db.add(entry)
    return entry


def changed(obj: Any, new: dict, fields: Iterable[str] | None = None) -> tuple[dict, dict]:
    """(old values, new values) of the fields that actually change."""
    before, after = {}, {}
    for field in fields if fields is not None else new:
        if field in new and getattr(obj, field) != new[field]:
            before[field] = getattr(obj, field)
            after[field] = new[field]
    return before, after


# ---------- Match results ----------
RESULT_FIELDS = ("status", "home_score", "away_score", "winner_team_id", "no_result",
                 "home_wickets", "away_wickets", "home_balls", "away_balls", "batted_first_team_id")


def result_of(m: Match) -> dict:
    """The parts of a match that make up its result (cricket fields only when they're set)."""
    snap = {f: getattr(m, f) for f in RESULT_FIELDS}
    return {k: v for k, v in snap.items() if v is not None or k in ("home_score", "away_score")}


def score_text(snap: dict) -> str:
    if snap.get("no_result"):
        return "no result"
    if snap.get("home_score") is None:
        return "no score"
    home, away = snap["home_score"], snap["away_score"]
    if snap.get("home_wickets") is not None or snap.get("home_balls") is not None:
        return f"{home}/{snap.get('home_wickets') or 0} v {away}/{snap.get('away_wickets') or 0}"
    return f"{home}–{away}"


def teams_of(m: Match) -> str:
    home = m.home_team.name if m.home_team else "TBD"
    away = m.away_team.name if m.away_team else "TBD"
    return f"{home} v {away}"
