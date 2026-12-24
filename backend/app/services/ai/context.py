"""The ArenaHub data sent to the AI with a question.

Read-only, and built from the same rules as the rest of the API: services/moderation.py decides who
may see a tournament, services/standings.py computes the tables. It never holds emails, player names,
review notes, stream keys or ids.

Every list says how many records there are in `total` and how many are included in `shown`, so the
model doesn't mistake a shortened list for the whole.
"""
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models import Match, MatchStatus, TeamStatus, Tournament, TournamentFormat, TournamentStatus, User, utcnow
from ..cricket import result_text
from ..moderation import can_view
from ..sports import is_cricket
from ..standings import compute_standings
from .contracts import AIContextCategory, AIContextSelection

MAX_LIST_ITEMS = 10  # tournaments and assigned matches
MAX_DETAIL_ITEMS = 30  # teams, table rows and matches of the chosen tournament
MAX_RULES_CHARS = 1500
# With the instructions, the question and the answer this fits the default context window
# (ARENAHUB_OLLAMA_CONTEXT_TOKENS). A longer prompt would be cut by Ollama without any error.
MAX_CONTEXT_BYTES = 12_000


class AIContextAccessError(Exception):
    """The requested tournament is missing or the caller may not see it."""


def _section(items: list, limit: int, total: int | None = None) -> dict:
    """A list with its real length. Put the most important items first: the rest are cut first."""
    shown = items[:limit]
    return {"total": len(items) if total is None else total, "shown": len(shown), "items": shown}


def _team_count(t: Tournament, status: TeamStatus) -> int:
    return sum(1 for team in t.teams if team.status == status)


def _summary(t: Tournament) -> dict:
    return {
        "name": t.name,
        "sport": t.sport,
        "format": t.format.value,
        "status": t.status.value,
        "start_date": t.start_date,
        "end_date": t.end_date,
        "venue": t.venue,
        "approved_teams": _team_count(t, TeamStatus.approved),
        "max_teams": t.max_teams,
    }


def _tournaments(db: Session, *conditions, pending: bool = False) -> dict:
    total = db.scalar(select(func.count(Tournament.id)).where(*conditions))
    rows = db.scalars(
        select(Tournament).where(*conditions)
        .order_by(Tournament.created_at.desc(), Tournament.id.desc()).limit(MAX_LIST_ITEMS)
    ).all()
    items = []
    for t in rows:
        item = _summary(t)
        if pending:
            item["pending_teams"] = _team_count(t, TeamStatus.pending)
            item["hidden_by_admin"] = t.hidden_at is not None
        items.append(item)
    return _section(items, MAX_LIST_ITEMS, total)


def _match(m: Match) -> dict:
    item = {
        "stage": f"Group {m.group_label}, {m.round_name}" if m.group_label else m.round_name,
        "home": m.home_team.name if m.home_team else None,
        "away": m.away_team.name if m.away_team else None,
        "status": m.status.value,
        "kickoff": m.scheduled_at,
        "venue": m.venue,
    }
    if m.status == MatchStatus.scheduled:
        return item
    item["home_score"], item["away_score"] = m.home_score, m.away_score
    if is_cricket(m.tournament.sport):
        item["home_wickets"], item["away_wickets"] = m.home_wickets, m.away_wickets
        item["result"] = result_text(m)
    if m.status == MatchStatus.completed:
        winner = {m.home_team_id: m.home_team, m.away_team_id: m.away_team}.get(m.winner_team_id)
        item["outcome"] = (
            "no result" if m.no_result else f"{winner.name} won" if winner and m.winner_team_id else "draw"
        )
    return item


def _assigned_matches(db: Session, user: User) -> dict:
    rows = db.scalars(
        select(Match).join(Tournament)
        .where(Match.scorer_id == user.id, Match.is_bye.is_(False), Tournament.hidden_at.is_(None))
    ).all()
    # What still needs the scorer comes first.
    rows = sorted(rows, key=lambda m: (m.status == MatchStatus.completed, m.scheduled_at or "9999", m.id))
    return _section([{"tournament": m.tournament.name, **_match(m)} for m in rows], MAX_LIST_ITEMS)


def _table(rows, cricket: bool) -> dict:
    items = []
    for position, r in enumerate(rows, start=1):
        item = {
            "position": position, "team": r.team_name, "played": r.played, "won": r.won, "drawn": r.drawn,
            "lost": r.lost, "scored": r.goals_for, "conceded": r.goals_against, "points": r.points,
        }
        if cricket:
            item["no_result"], item["net_run_rate"] = r.no_result, r.nrr
        items.append(item)
    return _section(items, MAX_DETAIL_ITEMS)


def _tournament_details(db: Session, user: User, tournament_id: int) -> dict:
    t = db.get(Tournament, tournament_id)
    if not can_view(user, t):
        raise AIContextAccessError()

    matches = sorted((m for m in t.matches if not m.is_bye), key=lambda m: (m.round, m.position))
    approved = [team for team in t.teams if team.status == TeamStatus.approved]
    champion = next((team.name for team in t.teams if team.id == t.champion_team_id), None)
    details = {
        **_summary(t),
        "champion": champion,
        "rules": t.rules[:MAX_RULES_CHARS] if t.rules else None,
        "rules_shortened": bool(t.rules and len(t.rules) > MAX_RULES_CHARS),
        "teams": _section(sorted(team.name for team in approved), MAX_DETAIL_ITEMS),
        "live_or_unconfirmed_matches": _section(
            [_match(m) for m in matches if m.status in (MatchStatus.live, MatchStatus.finished)], MAX_DETAIL_ITEMS),
        "results_latest_first": _section(
            [_match(m) for m in reversed(matches) if m.status == MatchStatus.completed], MAX_DETAIL_ITEMS),
        "upcoming_matches": _section(
            [_match(m) for m in matches if m.status == MatchStatus.scheduled], MAX_DETAIL_ITEMS),
    }
    if t.format != TournamentFormat.knockout:
        details["points"] = {"win": t.points_win, "draw": t.points_draw, "loss": t.points_loss}
        standings = compute_standings(t)
        if t.format == TournamentFormat.groups:
            details["teams_through_per_group"] = t.advance_per_group
            details["group_tables"] = {g.label: _table(g.table, standings.cricket) for g in standings.groups}
        else:
            details["table"] = _table(standings.table, standings.cricket)
    return details


def serialize_ai_context(context: dict) -> str:
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"))


def _sections(value) -> list[dict]:
    if not isinstance(value, dict):
        return []
    if "items" in value and "shown" in value:
        return [value]
    return [section for child in value.values() for section in _sections(child)]


def _fit(context: dict) -> None:
    """Shorten the biggest lists, last items first, until the context fits. `total` stays true."""
    while len(serialize_ai_context(context).encode()) > MAX_CONTEXT_BYTES:
        sections = [s for s in _sections(context) if s["items"]]
        if not sections:
            return  # nothing left to cut: names, rules and counts alone are well under the limit
        biggest = max(sections, key=lambda s: len(serialize_ai_context(s)))
        biggest["items"].pop()
        biggest["shown"] = len(biggest["items"])


def build_ai_context(db: Session, user: User, selection: AIContextSelection) -> dict:
    """Everything the caller selected and may see. Empty when nothing was selected."""
    if selection.is_empty():
        return {}
    context: dict = {"now_utc": utcnow().strftime("%Y-%m-%d %H:%M")}
    if selection.tournament_id is not None:
        context["tournament"] = _tournament_details(db, user, selection.tournament_id)
    if AIContextCategory.public_tournaments in selection.categories:
        context["public_tournaments"] = _tournaments(
            db, Tournament.status != TournamentStatus.draft, Tournament.hidden_at.is_(None))
    if AIContextCategory.owned_tournaments in selection.categories:
        context["my_tournaments"] = _tournaments(db, Tournament.organizer_id == user.id, pending=True)
    if AIContextCategory.assigned_scorer_matches in selection.categories:
        context["my_assigned_matches"] = _assigned_matches(db, user)
    _fit(context)
    return context
