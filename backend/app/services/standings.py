"""League points table and simple team statistics, recalculated from results."""
from ..models import MatchStatus, TeamStatus, Tournament
from ..schemas import StandingRow, StandingsOut, StatLeader


def compute_standings(tournament: Tournament) -> StandingsOut:
    rows = {
        t.id: StandingRow(team_id=t.id, team_name=t.name)
        for t in tournament.teams
        if t.status == TeamStatus.approved
    }
    real_matches = [m for m in tournament.matches if not m.is_bye]
    played = [m for m in real_matches if m.status == MatchStatus.completed]

    for m in played:
        home, away = rows.get(m.home_team_id), rows.get(m.away_team_id)
        if home is None or away is None:
            continue
        for row, scored, conceded in (
            (home, m.home_score, m.away_score),
            (away, m.away_score, m.home_score),
        ):
            row.played += 1
            row.goals_for += scored
            row.goals_against += conceded
            if m.winner_team_id == row.team_id:
                row.won += 1
                row.points += tournament.points_win
            elif m.winner_team_id is None:
                row.drawn += 1
                row.points += tournament.points_draw
            else:
                row.lost += 1
                row.points += tournament.points_loss

    for row in rows.values():
        row.goal_difference = row.goals_for - row.goals_against

    # Tiebreakers: points, goal difference, goals scored, then name
    table = sorted(
        rows.values(),
        key=lambda r: (-r.points, -r.goal_difference, -r.goals_for, r.team_name.lower()),
    )

    def leader(key, reverse=True):
        candidates = [r for r in table if r.played > 0]
        if not candidates:
            return None
        best = sorted(candidates, key=key, reverse=reverse)[0]
        return StatLeader(team_name=best.team_name, value=key(best))

    return StandingsOut(
        table=table,
        most_wins=leader(lambda r: r.won),
        best_attack=leader(lambda r: r.goals_for),
        best_defence=leader(lambda r: r.goals_against, reverse=False),
        matches_played=len(played),
        matches_total=len(real_matches),
    )
