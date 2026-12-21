"""Cricket results: checking a typed-in scorecard and describing the result.

A limited-overs match has one innings per side. Runs are stored in home_score / away_score, so
winners and brackets work as in other sports; wickets and legal balls are stored next to them for
net run rate (services/nrr.py). The side with more runs wins; level runs is a tie (a knockout
then needs the super-over winner). An abandoned league match is "no result".
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Match, MatchStatus, TournamentFormat
from ..schemas import ResultIn
from .fixtures import finish_league_if_done, record_result
from .nrr import ALL_OUT, BALLS_PER_OVER, balls_from_overs, overs_from_balls
from .sports import DEFAULT_OVERS


def quota_balls(match: Match) -> int:
    return (match.tournament.overs_per_innings or DEFAULT_OVERS) * BALLS_PER_OVER


def record_cricket_result(db: Session, match: Match, data: ResultIn) -> None:
    """Validate and store a scorecard (or a no result), then advance the bracket / table."""
    tournament = match.tournament
    if match.is_bye:
        raise HTTPException(400, "A bye has no result to enter")
    if match.home_team_id is None or match.away_team_id is None:
        raise HTTPException(400, "Both teams must be known before entering a result")

    if data.no_result:
        if tournament.format == TournamentFormat.knockout:
            raise HTTPException(400, "A knockout match needs a winner: replay it, or enter the "
                                     "result that decided it (e.g. a super over)")
        match.home_score = match.away_score = None
        match.home_wickets = match.away_wickets = None
        match.home_balls = match.away_balls = None
        match.batted_first_team_id = None
        match.winner_team_id = None
        match.no_result = True
        match.status = MatchStatus.completed
        finish_league_if_done(db, tournament)
        return

    missing = [label for label, v in (
        ("wickets", data.home_wickets), ("wickets", data.away_wickets),
        ("overs", data.home_overs), ("overs", data.away_overs),
        ("who batted first", data.batted_first_team_id),
    ) if v is None]
    if missing:
        raise HTTPException(400, f"A cricket result needs runs, wickets and overs for both sides "
                                 f"and who batted first (missing: {', '.join(dict.fromkeys(missing))})")
    if data.batted_first_team_id not in (match.home_team_id, match.away_team_id):
        raise HTTPException(400, "Who batted first must be one of the two teams")

    quota = quota_balls(match)
    balls = {}
    for side, overs in (("home", data.home_overs), ("away", data.away_overs)):
        try:
            balls[side] = balls_from_overs(overs)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        if balls[side] > quota:
            raise HTTPException(400, f"'{overs}' is more than the {overs_from_balls(quota)} overs an innings has here")

    first_home = data.batted_first_team_id == match.home_team_id
    chase_runs, chase_wickets, target_runs = ((data.away_score, data.away_wickets, data.home_score) if first_home
                                              else (data.home_score, data.home_wickets, data.away_score))
    if chase_runs > target_runs and chase_wickets >= ALL_OUT:
        raise HTTPException(400, "The side batting second passed the target, so it can't have lost all 10 wickets")

    # The figures go in first: completing the last league match ranks the table by net run rate.
    match.home_wickets, match.away_wickets = data.home_wickets, data.away_wickets
    match.home_balls, match.away_balls = balls["home"], balls["away"]
    match.batted_first_team_id = data.batted_first_team_id
    match.no_result = False
    record_result(db, match, data.home_score, data.away_score, data.winner_team_id)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def result_text(match: Match) -> str | None:
    """"CSE won by 23 runs", "EEE won by 4 wickets (7 balls left)", "Match tied", "No result".

    None until a cricket match is completed, and for results typed in as runs only.
    """
    if match.status != MatchStatus.completed:
        return None
    if match.no_result:
        return "No result"
    figures = (match.home_score, match.away_score, match.home_wickets, match.away_wickets,
               match.home_balls, match.away_balls, match.batted_first_team_id)
    if any(v is None for v in figures) or match.home_team is None or match.away_team is None:
        return None
    if match.home_score == match.away_score:
        winner = {match.home_team_id: match.home_team, match.away_team_id: match.away_team}.get(match.winner_team_id)
        return f"Match tied · {winner.name} won the super over" if winner else "Match tied"

    home_first = match.batted_first_team_id == match.home_team_id
    first_runs, second_runs = (match.home_score, match.away_score) if home_first else (match.away_score, match.home_score)
    second_wickets, second_balls = ((match.away_wickets, match.away_balls) if home_first
                                    else (match.home_wickets, match.home_balls))
    winner = match.home_team if match.home_score > match.away_score else match.away_team
    if first_runs > second_runs:
        return f"{winner.name} won by {_plural(first_runs - second_runs, 'run')}"
    text = f"{winner.name} won by {_plural(ALL_OUT - second_wickets, 'wicket')}"
    left = quota_balls(match) - second_balls
    return f"{text} ({_plural(left, 'ball')} left)" if left > 0 else text
