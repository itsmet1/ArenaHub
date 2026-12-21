"""Groups format: round-robin groups, then a knockout between the teams that go through.

The draw deals teams into groups in a snake (A B C D, then D C B A), so with teams in seed order
the strongest are spread across the groups. Each group plays a round robin; matchday N holds every
group's Nth round. The knockout bracket is created at the same time, with its first-round slots
labelled by where they're filled from: "A1" is the Group A winner, "B2" the Group B runner-up.
The slots are filled when the last group match is confirmed.

Bracket placement: qualifiers are seeded by finishing place, then group (A1, B1, ..., A2, B2, ...),
so group winners take the top seeds and, when the number of qualifiers isn't a power of two, the
byes (Group A's winner first). Each later tier (runners-up, thirds, ...) is then arranged so that
teams from the same group meet as late as possible: never in the first knockout round, and, with
two going through, only in the final (A1 v B2 and B1 v A2 sit in opposite halves).
"""
import itertools
import math

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Match, Team, Tournament, TournamentFormat

DEFAULT_GROUPS = 2
DEFAULT_ADVANCE = 2
MAX_GROUPS = 8
MAX_ADVANCE = 4


def is_groups(tournament: Tournament) -> bool:
    return tournament.format == TournamentFormat.groups


def group_labels(count: int) -> list[str]:
    """2 -> ["A", "B"]."""
    return [chr(ord("A") + i) for i in range(count)]


def min_teams(group_count: int, advance_per_group: int) -> int:
    """Every group needs at least one team more than it sends through."""
    return group_count * (advance_per_group + 1)


def settings_problem(group_count: int, advance_per_group: int, max_teams: int) -> str | None:
    """Why these settings can't work, or None."""
    need = min_teams(group_count, advance_per_group)
    if max_teams < need:
        return (f"{group_count} groups with {advance_per_group} going through from each need at "
                f"least {need} teams; raise the team limit or use fewer groups")
    return None


# ---------- The draw ----------
def snake_draw(teams: list, group_count: int) -> dict[str, list]:
    """Deal teams into groups: A B C D, D C B A, A B C D, ...  Group sizes differ by at most one."""
    labels = group_labels(group_count)
    groups: dict[str, list] = {label: [] for label in labels}
    for i, team in enumerate(teams):
        lap, pos = divmod(i, group_count)
        groups[labels[pos if lap % 2 == 0 else group_count - 1 - pos]].append(team)
    return groups


# ---------- Knockout placement ----------
def first_meeting_round(a: int, b: int) -> int:
    """Bracket slots a and b (0-based) can first meet in this round (1 = first round)."""
    r = 1
    while a // 2 ** r != b // 2 ** r:
        r += 1
    return r


def _clash_cost(slots: list[str | None], rounds: int, weight: int) -> int:
    """Lower is better: same-group pairs that can meet early cost far more than late ones."""
    cost = 0
    placed = [(i, code) for i, code in enumerate(slots) if code]
    for (i, a), (j, b) in itertools.combinations(placed, 2):
        if a[0] == b[0]:
            cost += weight ** (rounds - first_meeting_round(i, j))
    return cost


def knockout_slots(group_count: int, advance_per_group: int) -> list[str | None]:
    """First-round slots of the knockout, two per match: codes like "A1", None for a bye."""
    from .fixtures import seeding_order

    labels = group_labels(group_count)
    qualifiers = group_count * advance_per_group
    size = 2 ** math.ceil(math.log2(qualifiers))
    rounds = int(math.log2(size))
    order = seeding_order(size)  # slot -> seed
    slot_of_seed = {seed: i for i, seed in enumerate(order)}
    slots: list[str | None] = [None] * size
    weight = qualifiers + 1
    for place in range(1, advance_per_group + 1):
        seeds = range((place - 1) * group_count + 1, place * group_count + 1)
        tier = [f"{label}{place}" for label in labels]
        if place == 1:
            choice: tuple[str, ...] = tuple(tier)  # winners: A1 seed 1, B1 seed 2, ...
        else:
            best = None
            for perm in itertools.permutations(tier):
                trial = list(slots)
                for seed, code in zip(seeds, perm):
                    trial[slot_of_seed[seed]] = code
                cost = _clash_cost(trial, rounds, weight)
                if best is None or cost < best[0]:
                    best = (cost, perm)
                    if cost == 0:
                        break
            choice = best[1]
        for seed, code in zip(seeds, choice):
            slots[slot_of_seed[seed]] = code
    return slots


def slot_name(code: str | None) -> str:
    """'A1' -> 'Group A winner', 'B2' -> 'Group B runner-up', 'C3' -> 'Group C 3rd'."""
    if not code:
        return "TBD"
    place = int(code[1:])
    rank = {1: "winner", 2: "runner-up", 3: "3rd", 4: "4th"}.get(place, f"#{place}")
    return f"Group {code[0]} {rank}"


# ---------- Fixtures ----------
def generate_groups(db: Session, tournament: Tournament, teams: list[Team], double: bool) -> list[Match]:
    from .fixtures import build_bracket, round_robin_pairs

    group_count = tournament.group_count or DEFAULT_GROUPS
    advance = tournament.advance_per_group or DEFAULT_ADVANCE
    need = min_teams(group_count, advance)
    if len(teams) < need:
        raise HTTPException(400, f"{group_count} groups with {advance} going through from each need at "
                                 f"least {need} approved teams; {len(teams)} are approved")
    groups = snake_draw(teams, group_count)

    created: list[Match] = []
    schedules = {}
    for label, members in groups.items():
        for team in members:
            team.group_label = label
        days = round_robin_pairs([t.id for t in members])
        if double:
            days += [[(b, a) for a, b in day] for day in days]
        schedules[label] = days
    matchdays = max(len(days) for days in schedules.values())
    for r in range(matchdays):
        position = 0
        for label, days in schedules.items():
            for home, away in days[r] if r < len(days) else []:
                m = Match(tournament=tournament, round=r + 1, round_name=f"Matchday {r + 1}",
                          position=position, home_team_id=home, away_team_id=away,
                          venue=tournament.venue, group_label=label)
                db.add(m)
                created.append(m)
                position += 1
    db.flush()

    knockout = build_bracket(db, tournament, knockout_slots(group_count, advance), first_round=matchdays + 1)
    for m in knockout:
        m.venue = tournament.venue
    return created + knockout
