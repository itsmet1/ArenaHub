"""Fixture generation and result handling.

Knockout: a single-elimination bracket. If the number of teams is not a power
of two, the top seeds get byes (they go straight to the next round).

League: a round robin using the "circle method", so every team plays every
other team once (or twice, home and away, for a double round robin).
"""
import math
import random

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Match, MatchStatus, Team, Tournament, TournamentFormat, TournamentStatus


# ---------- Knockout ----------
def seeding_order(size: int) -> list[int]:
    """Standard bracket order, so seed 1 and seed 2 can only meet in the final.

    size=8 -> [1, 8, 4, 5, 2, 7, 3, 6]  (pairs: 1v8, 4v5, 2v7, 3v6)
    """
    order = [1, 2]
    while len(order) < size:
        total = len(order) * 2 + 1
        order = [x for seed in order for x in (seed, total - seed)]
    return order[:size]


def knockout_round_name(matches_in_round: int) -> str:
    return {1: "Final", 2: "Semi-finals", 4: "Quarter-finals"}.get(
        matches_in_round, f"Round of {matches_in_round * 2}"
    )


def generate_knockout(db: Session, tournament: Tournament, teams: list[Team]) -> list[Match]:
    size = 2 ** math.ceil(math.log2(len(teams)))
    num_rounds = int(math.log2(size))
    order = seeding_order(size)
    # teams[0] is seed 1, teams[1] is seed 2, ...
    slot_teams = [teams[s - 1] if s <= len(teams) else None for s in order]

    rounds: list[list[Match]] = []
    for r in range(1, num_rounds + 1):
        count = size // (2**r)
        name = knockout_round_name(count)
        round_matches = []
        for p in range(count):
            m = Match(tournament=tournament, round=r, round_name=name, position=p)
            if r == 1:
                home, away = slot_teams[2 * p], slot_teams[2 * p + 1]
                m.home_team_id = home.id if home else None
                m.away_team_id = away.id if away else None
            db.add(m)
            round_matches.append(m)
        rounds.append(round_matches)
    db.flush()  # assigns ids

    # Link each match to the one its winner moves into
    for r in range(num_rounds - 1):
        for p, m in enumerate(rounds[r]):
            m.next_match_id = rounds[r + 1][p // 2].id
            m.next_slot = "home" if p % 2 == 0 else "away"

    # Byes: the lone team wins automatically and moves on
    for m in rounds[0]:
        if m.home_team_id is None or m.away_team_id is None:
            m.is_bye = True
            m.status = MatchStatus.completed
            m.winner_team_id = m.home_team_id or m.away_team_id
            _move_winner_forward(db, m)

    return [m for rnd in rounds for m in rnd]


def _move_winner_forward(db: Session, match: Match) -> None:
    if match.next_match_id is None:
        return
    nxt = db.get(Match, match.next_match_id)
    if match.next_slot == "home":
        nxt.home_team_id = match.winner_team_id
    else:
        nxt.away_team_id = match.winner_team_id


# ---------- League ----------
def round_robin_pairs(team_ids: list[int]) -> list[list[tuple[int, int]]]:
    """Return matchdays; each matchday is a list of (home_id, away_id)."""
    ids: list[int | None] = list(team_ids)
    if len(ids) % 2 == 1:
        ids.append(None)  # None = this team rests this matchday
    n = len(ids)
    matchdays = []
    for rnd in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = ids[i], ids[n - 1 - i]
            if a is None or b is None:
                continue
            # Alternate home/away so the fixed team isn't always at home
            if i == 0 and rnd % 2 == 1:
                a, b = b, a
            pairs.append((a, b))
        matchdays.append(pairs)
        ids = [ids[0], ids[-1]] + ids[1:-1]  # rotate everyone except the first
    return matchdays


def generate_league(
    db: Session, tournament: Tournament, teams: list[Team], double: bool
) -> list[Match]:
    matchdays = round_robin_pairs([t.id for t in teams])
    if double:
        matchdays += [[(b, a) for a, b in day] for day in matchdays]
    created = []
    for r, day in enumerate(matchdays, start=1):
        for p, (home, away) in enumerate(day):
            m = Match(
                tournament=tournament,
                round=r,
                round_name=f"Matchday {r}",
                position=p,
                home_team_id=home,
                away_team_id=away,
                venue=tournament.venue,
            )
            db.add(m)
            created.append(m)
    db.flush()
    return created


def generate_fixtures(
    db: Session, tournament: Tournament, teams: list[Team], shuffle: bool, double: bool
) -> list[Match]:
    if len(teams) < 2:
        raise HTTPException(400, "At least 2 approved teams are needed to generate fixtures")
    teams = list(teams)
    if shuffle:
        random.shuffle(teams)
    if tournament.format == TournamentFormat.knockout:
        return generate_knockout(db, tournament, teams)
    if tournament.format == TournamentFormat.groups:
        # The group draw and the knockout bracket come in the next step.
        raise HTTPException(400, "Group stage fixtures aren't available yet")
    return generate_league(db, tournament, teams, double)


# ---------- Results ----------
def record_result(
    db: Session,
    match: Match,
    home_score: int,
    away_score: int,
    winner_team_id: int | None,
) -> None:
    tournament = match.tournament
    if match.is_bye:
        raise HTTPException(400, "A bye has no result to enter")
    if match.home_team_id is None or match.away_team_id is None:
        raise HTTPException(400, "Both teams must be known before entering a result")

    is_knockout = tournament.format == TournamentFormat.knockout
    if is_knockout and match.status == MatchStatus.completed and match.next_match_id:
        nxt = db.get(Match, match.next_match_id)
        if nxt.status != MatchStatus.scheduled:
            raise HTTPException(409, "The next round match has already started; can't change this result")

    if home_score > away_score:
        winner = match.home_team_id
    elif away_score > home_score:
        winner = match.away_team_id
    elif is_knockout:
        if winner_team_id not in (match.home_team_id, match.away_team_id):
            raise HTTPException(400, "Knockout draw: choose the winner (e.g. on penalties)")
        winner = winner_team_id
    else:
        winner = None  # league draw

    match.home_score = home_score
    match.away_score = away_score
    match.winner_team_id = winner
    match.status = MatchStatus.completed

    if is_knockout:
        if match.next_match_id:
            _move_winner_forward(db, match)
        else:  # this was the final
            tournament.champion_team_id = winner
            tournament.status = TournamentStatus.completed
    else:
        finish_league_if_done(db, tournament)


def finish_league_if_done(db: Session, tournament: Tournament) -> None:
    """When the last league match is completed, the table's leader becomes the champion."""
    db.flush()
    if all(m.status == MatchStatus.completed for m in tournament.matches):
        from .standings import compute_standings

        table = compute_standings(tournament).table
        tournament.champion_team_id = table[0].team_id if table else None
        tournament.status = TournamentStatus.completed
