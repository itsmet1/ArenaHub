"""The ArenaHub data sent to the AI with a question.

Read-only, and built from the same rules as the rest of the API: services/moderation.py decides who
may see a tournament, services/standings.py computes the tables. It never holds emails, player names,
review notes, stream keys or ids.

The model is unreliable at comparing dates and picking rows out of a list, so those answers are worked
out here: overdue matches are kept apart from upcoming ones, results name the winner with the score, and
teams waiting for approval are counted.

Every list says how many records there are in `total` and how many are included in `shown`, so the
model doesn't mistake a shortened list for the whole.
"""
import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models import Match, MatchStatus, Team, TeamStatus, Tournament, TournamentFormat, TournamentStatus, User
from ..cricket import result_text
from ..match_times import describe_kickoff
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
# Said in words: given a null, the model filled in the venue of another tournament.
NOT_SET = "not set"
UNDECIDED = "not decided yet"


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
        "start_date": t.start_date or NOT_SET,
        "end_date": t.end_date or NOT_SET,
        "venue": t.venue or NOT_SET,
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


def _waiting_teams(db: Session, user: User) -> dict:
    rows = db.execute(
        select(Tournament.name, func.count(Team.id)).join(Team, Team.tournament_id == Tournament.id)
        .where(Tournament.organizer_id == user.id, Team.status == TeamStatus.pending)
        .group_by(Tournament.id, Tournament.name).order_by(func.count(Team.id).desc(), Tournament.id)
    ).all()
    return {
        "total_teams": sum(count for _, count in rows),
        "tournaments": _section([{"tournament": name, "teams_waiting": count} for name, count in rows], MAX_LIST_ITEMS),
    }


def _kickoff(m: Match) -> datetime | None:
    try:
        at = datetime.fromisoformat(m.scheduled_at) if m.scheduled_at else None
    except ValueError:
        return None
    return at.replace(tzinfo=timezone.utc) if at and at.tzinfo is None else at  # older rows have no offset


def _not_started(matches: list[Match]) -> tuple[list[Match], list[Match]]:
    """(upcoming, overdue) scheduled matches, both by kickoff. Matches without a time are upcoming, last."""
    now = datetime.now(timezone.utc)
    timed = sorted(((at, m) for m in matches if m.status == MatchStatus.scheduled and (at := _kickoff(m))),
                   key=lambda pair: pair[0])
    untimed = [m for m in matches if m.status == MatchStatus.scheduled and not _kickoff(m)]
    return [m for at, m in timed if at >= now] + untimed, [m for at, m in timed if at < now]


def _outcome(m: Match) -> str:
    if m.no_result:
        return "no result"
    winner = {m.home_team_id: m.home_team, m.away_team_id: m.away_team}.get(m.winner_team_id) if m.winner_team_id else None
    if is_cricket(m.tournament.sport):  # "result" has the margin
        return f"{winner.name} won" if winner else "draw"
    if m.home_score is None or m.away_score is None:
        return f"{winner.name} won" if winner else "unknown"
    high, low = max(m.home_score, m.away_score), min(m.home_score, m.away_score)
    if winner is None:
        return f"{high}-{low} draw"
    return f"{winner.name} won {high}-{low}" if high != low else f"{winner.name} won a tie-break after {high}-{low}"


def _match(m: Match) -> dict:
    item = {
        "stage": f"Group {m.group_label}, {m.round_name}" if m.group_label else m.round_name,
        "home": m.home_team.name if m.home_team else UNDECIDED,
        "away": m.away_team.name if m.away_team else UNDECIDED,
        "status": m.status.value,
        "kickoff": describe_kickoff(m.scheduled_at) if m.scheduled_at else NOT_SET,
        "venue": m.venue or NOT_SET,
    }
    if m.status == MatchStatus.scheduled:
        return item
    item["home_score"], item["away_score"] = m.home_score, m.away_score
    if is_cricket(m.tournament.sport):
        item["home_wickets_lost"], item["away_wickets_lost"] = m.home_wickets, m.away_wickets
        item["result"] = result_text(m)
    if m.status == MatchStatus.completed:
        item["outcome"] = _outcome(m)
    return item


def _overdue(m: Match) -> dict:
    return {**_match(m), "status": "overdue, result missing"}  # "scheduled" was taken for upcoming


def _next(upcoming: list[Match]) -> dict | str:
    """The next match in its own field: models otherwise pick an overdue or a later one."""
    if not upcoming:
        return "none: no upcoming match"
    m = upcoming[0]
    return {"tournament": m.tournament.name, **_match(m), "kickoff_is_set": _kickoff(m) is not None}


def _assigned_matches(db: Session, user: User) -> dict:
    rows = db.scalars(
        select(Match).join(Tournament)
        .where(Match.scorer_id == user.id, Match.is_bye.is_(False), Tournament.hidden_at.is_(None))
        .order_by(Match.id)
    ).all()
    upcoming, overdue = _not_started(rows)

    def section(matches: list[Match], describe=_match) -> dict:
        return _section([{"tournament": m.tournament.name, **describe(m)} for m in matches], MAX_LIST_ITEMS)

    return {
        "total_matches": len(rows),
        "next_match": _next(upcoming),
        "live_or_unconfirmed": section([m for m in rows if m.status in (MatchStatus.live, MatchStatus.finished)]),
        "upcoming_next_first": section(upcoming),
        "overdue_without_result": section(overdue, _overdue),
        "completed": section([m for m in rows if m.status == MatchStatus.completed]),
    }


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


def _bracket(t: Tournament, matches: list[Match], approved: list[Team]) -> dict:
    """Who got how far in the knockout matches. Teams that haven't played yet are still in."""
    knockout = [m for m in matches if not m.group_label]
    out = {
        team.name for m in knockout if m.status == MatchStatus.completed and m.winner_team_id
        for team in (m.home_team, m.away_team) if team and team.id != m.winner_team_id
    }
    reached: dict[str, list[str]] = {}
    for m in knockout:
        if t.format == TournamentFormat.knockout and m.round == 1:
            continue  # everybody starts there
        names = reached.setdefault(m.round_name, [])
        names += [team.name for team in (m.home_team, m.away_team) if team]
    bracket = {
        "teams_that_reached": {name: _section(teams, MAX_DETAIL_ITEMS) for name, teams in reached.items()},
        "knocked_out": _section(sorted(out), MAX_DETAIL_ITEMS),
    }
    if t.format == TournamentFormat.knockout:
        bracket["still_in"] = _section(sorted(team.name for team in approved if team.name not in out), MAX_DETAIL_ITEMS)
    return bracket


def _tournament_details(db: Session, user: User, tournament_id: int) -> dict:
    t = db.get(Tournament, tournament_id)
    if not can_view(user, t):
        raise AIContextAccessError()

    matches = sorted((m for m in t.matches if not m.is_bye), key=lambda m: (m.round, m.position))
    approved = [team for team in t.teams if team.status == TeamStatus.approved]
    champion = next((team.name for team in t.teams if team.id == t.champion_team_id), None)
    upcoming, overdue = _not_started(matches)
    details = {
        **_summary(t),
        "champion": champion or UNDECIDED,
        "rules": t.rules[:MAX_RULES_CHARS] if t.rules else None,
        "rules_shortened": bool(t.rules and len(t.rules) > MAX_RULES_CHARS),
        "teams": _section(sorted(team.name for team in approved), MAX_DETAIL_ITEMS),
        "live_or_unconfirmed_matches": _section(
            [_match(m) for m in matches if m.status in (MatchStatus.live, MatchStatus.finished)], MAX_DETAIL_ITEMS),
        "results_latest_first": _section(
            [_match(m) for m in reversed(matches) if m.status == MatchStatus.completed], MAX_DETAIL_ITEMS),
        "next_match": _next(upcoming),
        "upcoming_matches_next_first": _section([_match(m) for m in upcoming], MAX_DETAIL_ITEMS),
        "overdue_matches_without_result": _section([_overdue(m) for m in overdue], MAX_DETAIL_ITEMS),
    }
    if t.format != TournamentFormat.league:
        details["bracket"] = _bracket(t, matches, approved)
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
    context: dict = {"now": describe_kickoff(datetime.now().astimezone().isoformat(timespec="minutes"))}
    if selection.tournament_id is not None:
        context["tournament"] = _tournament_details(db, user, selection.tournament_id)
    if AIContextCategory.public_tournaments in selection.categories:
        context["public_tournaments"] = _tournaments(
            db, Tournament.status != TournamentStatus.draft, Tournament.hidden_at.is_(None))
    if AIContextCategory.owned_tournaments in selection.categories:
        context["my_tournaments"] = _tournaments(db, Tournament.organizer_id == user.id, pending=True)
        context["my_teams_waiting_for_approval"] = _waiting_teams(db, user)
    if AIContextCategory.assigned_scorer_matches in selection.categories:
        context["my_assigned_matches"] = _assigned_matches(db, user)
    _fit(context)
    return context
