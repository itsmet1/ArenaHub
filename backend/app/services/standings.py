"""League points table and simple team statistics, recalculated from results.

Only completed matches count. Football and most sports rank by points, then goal (score)
difference, then goals scored. Cricket ranks by points, then net run rate (services/nrr.py), then
wins; a match with no result gives both sides the tie points and stays out of net run rate.
The groups format has one table per group, from that group's matches.
"""
from ..models import Match, MatchStatus, TeamStatus, Tournament, TournamentFormat
from ..schemas import GroupTable, StandingRow, StandingsOut, StatLeader
from .nrr import BALLS_PER_OVER, Innings, RunRate
from .sports import DEFAULT_OVERS, is_cricket


def innings_of(m: Match) -> tuple[Innings, Innings] | None:
    """Home and away innings, or None when the overs weren't entered (left out of NRR)."""
    figures = (m.home_score, m.home_wickets, m.home_balls, m.away_score, m.away_wickets, m.away_balls)
    if any(v is None for v in figures):
        return None
    hr, hw, hb, ar, aw, ab = figures
    return Innings(hr, hw, hb), Innings(ar, aw, ab)


def rank(tournament: Tournament, teams: list, matches: list[Match]) -> list[StandingRow]:
    """The table for these teams from these matches (only completed ones count)."""
    cricket = is_cricket(tournament.sport)
    quota = (tournament.overs_per_innings or DEFAULT_OVERS) * BALLS_PER_OVER
    rows = {t.id: StandingRow(team_id=t.id, team_name=t.name) for t in teams}
    rates = {team_id: RunRate() for team_id in rows}

    for m in matches:
        if m.is_bye or m.status != MatchStatus.completed:
            continue
        home, away = rows.get(m.home_team_id), rows.get(m.away_team_id)
        if home is None or away is None:
            continue
        if m.no_result:
            for row in (home, away):
                row.played += 1
                row.no_result += 1
                row.points += tournament.points_draw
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
        if cricket and (inns := innings_of(m)):
            rates[home.team_id].add(inns[0], inns[1], quota)
            rates[away.team_id].add(inns[1], inns[0], quota)

    exact_nrr: dict[int, float] = {}
    for row in rows.values():
        row.goal_difference = row.goals_for - row.goals_against
        if cricket:
            rate = rates[row.team_id]
            row.balls_faced, row.balls_bowled = rate.balls_faced, rate.balls_bowled
            if rate.nrr is not None:
                exact_nrr[row.team_id] = rate.nrr
                row.nrr = round(rate.nrr, 3)

    if cricket:
        # Points, net run rate (unrounded; none yet counts as 0), wins, then name
        def order(r: StandingRow):
            return (-r.points, -exact_nrr.get(r.team_id, 0.0), -r.won, r.team_name.lower())
    else:
        # Points, goal difference, goals scored, then name
        def order(r: StandingRow):
            return (-r.points, -r.goal_difference, -r.goals_for, r.team_name.lower())
    return sorted(rows.values(), key=order)


def group_tables(tournament: Tournament) -> list[GroupTable]:
    """One table per group, in group order (groups format)."""
    approved = [t for t in tournament.teams if t.status == TeamStatus.approved and t.group_label]
    labels = sorted({t.group_label for t in approved})
    tables = []
    for label in labels:
        matches = [m for m in tournament.matches if m.group_label == label]
        tables.append(GroupTable(
            label=label,
            table=rank(tournament, [t for t in approved if t.group_label == label], matches),
            advance=tournament.advance_per_group or 0,
            complete=all(m.status == MatchStatus.completed for m in matches),
        ))
    return tables


def compute_standings(tournament: Tournament) -> StandingsOut:
    if tournament.format == TournamentFormat.groups:
        groups = group_tables(tournament)
        table: list[StandingRow] = []
        rows = [row for g in groups for row in g.table]
        counted = [m for m in tournament.matches if m.group_label and not m.is_bye]
    else:
        groups = []
        teams = [t for t in tournament.teams if t.status == TeamStatus.approved]
        table = rank(tournament, teams, tournament.matches)
        rows = table
        counted = [m for m in tournament.matches if not m.is_bye]

    def leader(key, reverse=True):
        candidates = [r for r in rows if r.played > r.no_result]
        if not candidates:
            return None
        best = sorted(candidates, key=key, reverse=reverse)[0]
        return StatLeader(team_name=best.team_name, value=key(best))

    return StandingsOut(
        table=table,
        groups=groups,
        most_wins=leader(lambda r: r.won),
        best_attack=leader(lambda r: r.goals_for),
        best_defence=leader(lambda r: r.goals_against, reverse=False),
        matches_played=sum(1 for m in counted if m.status == MatchStatus.completed),
        matches_total=len(counted),
        cricket=is_cricket(tournament.sport),
    )
