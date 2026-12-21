"""Player and team statistics worked out from live-scoring events.

Counts every event that wasn't undone, in matches that are live, finished or confirmed, so the
list moves during a match. Matches whose result was only typed in have no events and add nothing.
"""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Match, MatchEvent, Tournament
from ..schemas import PlayerStat, StatsOut, TeamCards
from .sports import is_cricket, rules_for

TOP = 10


def compute_stats(db: Session, tournament: Tournament) -> StatsOut:
    rules = rules_for(tournament.sport, tournament.category)
    if is_cricket(tournament.sport):
        rules = None  # cricket events don't name the batter, so there are no player tables yet
    if rules is None:
        return StatsOut(score_unit=None, top_scorers=[], cards=[], matches_with_events=0)
    events = db.scalars(
        select(MatchEvent)
        .join(Match, Match.id == MatchEvent.match_id)
        .where(Match.tournament_id == tournament.id, MatchEvent.voided_at.is_(None))
        .order_by(MatchEvent.match_id, MatchEvent.seq)
    ).all()
    names = {t.id: t.name for t in tournament.teams}

    # A player's own scoring events (own goals count for the other side, not for the player).
    scoring = {k for k, s in rules.kinds.items() if s.scores and s.allows_player and not s.for_opponent}
    totals: dict[tuple[int, str], int] = defaultdict(int)
    matches: dict[tuple[int, str], set[int]] = defaultdict(set)
    cards: dict[int, dict[str, int]] = defaultdict(lambda: {"yellow": 0, "red": 0})
    for e in events:
        if e.kind in scoring and e.player_name and e.team_id is not None:
            key = (e.team_id, e.player_name)
            totals[key] += e.value
            matches[key].add(e.match_id)
        elif e.kind in ("yellow", "red") and e.team_id is not None:
            cards[e.team_id][e.kind] += 1

    top = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0][1].lower()))[:TOP]
    return StatsOut(
        score_unit=rules.score_unit,
        top_scorers=[
            PlayerStat(player_name=name, team_id=team_id, team_name=names.get(team_id, "?"), value=value,
                       matches=len(matches[(team_id, name)]))
            for (team_id, name), value in top
        ],
        cards=sorted(
            (TeamCards(team_id=tid, team_name=names.get(tid, "?"), **c) for tid, c in cards.items()),
            key=lambda c: (-c.red, -c.yellow, c.team_name.lower()),
        ),
        matches_with_events=len({e.match_id for e in events}),
    )
