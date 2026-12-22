"""Cricket results: checking a typed-in scorecard and describing the result.

A limited-overs match has one innings per side. Runs are stored in home_score / away_score, so
winners and brackets work as in other sports; wickets and legal balls are stored next to them for
net run rate (services/nrr.py). The side with more runs wins; level runs is a tie (a knockout
then needs the super-over winner). An abandoned league match is "no result".
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Match, MatchStatus
from ..schemas import ResultIn
from .fixtures import after_table_result, check_result_can_change, is_knockout_match, record_result
from .nrr import ALL_OUT, BALLS_PER_OVER, balls_from_overs, overs_from_balls
from .sports import DEFAULT_OVERS, INNINGS_BREAK, PERIOD, SECOND_INNINGS, SportRules


def quota_balls(match: Match) -> int:
    return (match.tournament.overs_per_innings or DEFAULT_OVERS) * BALLS_PER_OVER


def record_cricket_result(db: Session, match: Match, data: ResultIn) -> None:
    """Validate and store a scorecard (or a no result), then advance the bracket / table."""
    if match.is_bye:
        raise HTTPException(400, "A bye has no result to enter")
    if match.home_team_id is None or match.away_team_id is None:
        raise HTTPException(400, "Both teams must be known before entering a result")

    if data.no_result:
        if is_knockout_match(match):
            raise HTTPException(400, "A knockout match needs a winner: replay it, or enter the "
                                     "result that decided it (e.g. a super over)")
        check_result_can_change(db, match)
        match.home_score = match.away_score = None
        match.home_wickets = match.away_wickets = None
        match.home_balls = match.away_balls = None
        match.batted_first_team_id = None
        match.winner_team_id = None
        match.no_result = True
        match.status = MatchStatus.completed
        after_table_result(db, match)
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


def result_text(match: Match, provisional: bool = False) -> str | None:
    """"CSE won by 23 runs", "EEE won by 4 wickets (7 balls left)", "Match tied", "No result".

    None until a cricket match is completed (or, with `provisional`, while it is live or waiting
    for confirmation), and for results typed in as runs only.
    """
    allowed = (MatchStatus.completed, MatchStatus.live, MatchStatus.finished) if provisional else (MatchStatus.completed,)
    if match.status not in allowed:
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


# ---------- live scoring ----------
# The team on a cricket event is the batting side. Wickets, legal balls and who batted first are
# worked out from the events that aren't voided, the same way the runs are, so undo stays correct.

def _side_of(m: Match, team_id: int | None) -> str | None:
    return "home" if team_id == m.home_team_id else "away" if team_id == m.away_team_id else None


def recompute_live(m: Match, rules: SportRules) -> None:
    """Set wickets, balls and the batting order from the live events (runs come from rules.score)."""
    wickets = {"home": 0, "away": 0}
    balls = {"home": 0, "away": 0}
    first = None
    for e in m.events:
        spec = rules.all_kinds.get(e.kind)
        side = _side_of(m, e.team_id)
        if e.voided_at is not None or spec is None or side is None:
            continue
        first = first or e.team_id
        balls[side] += spec.legal_ball
        wickets[side] += spec.wicket
    m.home_wickets, m.away_wickets = wickets["home"], wickets["away"]
    m.home_balls, m.away_balls = balls["home"], balls["away"]
    m.batted_first_team_id = first
    m.no_result = False


def check_delivery(m: Match, rules: SportRules, kind: str, side: str | None) -> int | None:
    """Refuse a ball that can't happen; return the innings' legal balls once it's bowled.

    The 1st innings belongs to whoever faces the first ball; in the 2nd innings only the other
    side bats. An innings ends at 10 wickets or when its overs are used up, and a chase ends once
    the target is passed.
    """
    spec = rules.all_kinds.get(kind)
    if spec is None or side is None or kind == PERIOD:
        return None
    team = m.home_team if side == "home" else m.away_team
    if m.period == INNINGS_BREAK:
        raise HTTPException(400, "It's the innings break. Start the 2nd innings first.")
    first = _side_of(m, m.batted_first_team_id)
    other = {"home": "away", "away": "home"}
    if m.period == SECOND_INNINGS:
        if first is None:
            raise HTTPException(400, "The 1st innings hasn't had a ball yet")
        if side == first:
            raise HTTPException(400, f"{team.name} batted in the 1st innings. In the 2nd innings "
                                     f"{(m.home_team if other[first] == 'home' else m.away_team).name} bats.")
    elif first is not None and side != first:
        raise HTTPException(400, f"It's the 1st innings and {team.name} isn't batting. "
                                 "Start the 2nd innings to switch.")

    wickets = m.home_wickets if side == "home" else m.away_wickets
    balls = m.home_balls if side == "home" else m.away_balls
    wickets, balls = wickets or 0, balls or 0
    if wickets >= ALL_OUT:
        raise HTTPException(400, f"{team.name} are all out")
    if balls >= quota_balls(m):
        raise HTTPException(400, f"{team.name} have used all {overs_from_balls(quota_balls(m))} overs")
    if m.period == SECOND_INNINGS:
        runs = m.home_score if side == "home" else m.away_score
        target = m.away_score if side == "home" else m.home_score
        if (runs or 0) > (target or 0):
            raise HTTPException(400, f"{team.name} have already passed the target")
    return balls + spec.legal_ball


def innings_over(m: Match, side: str) -> bool:
    """All out, overs used up, or (batting second) past the target."""
    wickets = (m.home_wickets if side == "home" else m.away_wickets) or 0
    balls = (m.home_balls if side == "home" else m.away_balls) or 0
    if wickets >= ALL_OUT or balls >= quota_balls(m):
        return True
    first = _side_of(m, m.batted_first_team_id)
    if first is not None and side != first:
        runs = (m.home_score if side == "home" else m.away_score) or 0
        target = (m.away_score if side == "home" else m.home_score) or 0
        return runs > target
    return False


def _rate(runs: int, balls: int) -> str:
    return f"{runs * BALLS_PER_OVER / balls:.2f}"


def live_text(match: Match) -> str | None:
    """One line about a live cricket match, for the match page, fixtures and the stream overlay.

    1st innings: "ME Titans 16/1 (0.5 ov) · RR 19.20". Innings break: "Target 18 for Civil Royals".
    The chase: "Civil Royals need 5 from 9 balls · RRR 3.33". Once the match is decided, the result
    (provisional until the organizer confirms it).
    """
    if match.status not in (MatchStatus.live, MatchStatus.finished) or match.home_team is None or match.away_team is None:
        return None
    first = _side_of(match, match.batted_first_team_id)
    if first is None:
        return None
    second = "away" if first == "home" else "home"
    team = {"home": match.home_team, "away": match.away_team}
    runs = {"home": match.home_score or 0, "away": match.away_score or 0}
    wickets = {"home": match.home_wickets or 0, "away": match.away_wickets or 0}
    balls = {"home": match.home_balls or 0, "away": match.away_balls or 0}
    quota = quota_balls(match)
    second_started = match.period == SECOND_INNINGS or balls[second] > 0 or match.status == MatchStatus.finished

    if not second_started:
        if match.period == INNINGS_BREAK or innings_over(match, first):
            return f"Target {runs[first] + 1} for {team[second].name}"
        line = f"{team[first].name} {runs[first]}/{wickets[first]} ({overs_from_balls(balls[first])} ov)"
        return f"{line} · RR {_rate(runs[first], balls[first])}" if balls[first] else line

    if innings_over(match, second) or match.status == MatchStatus.finished:
        return result_text(match, provisional=True)
    need = runs[first] + 1 - runs[second]
    left = quota - balls[second]
    return (f"{team[second].name} need {_plural(need, 'run')} from {_plural(left, 'ball')}"
            f" · RRR {_rate(need, left)}")


def batting_side(m: Match) -> str | None:
    """Who is batting now (or batted last): "home", "away", or None before the first ball."""
    first = _side_of(m, m.batted_first_team_id)
    if first is None:
        return None
    second = "away" if first == "home" else "home"
    second_balls = (m.away_balls if second == "away" else m.home_balls) or 0
    return second if m.period == SECOND_INNINGS or second_balls > 0 else first
