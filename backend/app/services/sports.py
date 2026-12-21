"""Live-scoring rules per kind of sport: which events exist and how they add up to a score.

Three rule sets cover the sports ArenaHub offers:

- Football (also eFootball / FIFA): goals, own goals, cards and fixed periods.
- Esports (Valorant, CS2, Dota 2, PUBG Mobile): maps or games won; periods are free text ("Map 2").
- Points (basketball, volleyball, badminton, table tennis): points of the allowed sizes.
- Cricket: one event per delivery (runs, wide, no-ball, byes, wicket); services/cricket.py adds
  wickets, overs and the innings checks on top.
"""
from dataclasses import dataclass, field
from typing import Iterable, Optional

PERIOD = "period"  # every rule set accepts period changes; they never change the score


@dataclass(frozen=True)
class EventKind:
    label: str
    needs_team: bool = True
    allows_player: bool = False
    scores: bool = False        # counts towards the score
    for_opponent: bool = False  # the point goes to the other team (own goal)
    values: tuple[int, ...] = ()  # allowed values for this kind; empty: the rule set's values
    legal_ball: bool = False    # cricket: counts as one of the over's six balls
    wicket: bool = False        # cricket: a wicket falls


@dataclass(frozen=True)
class SportRules:
    key: str
    score_unit: str                      # shown next to the score: "goals", "maps", "points"
    kinds: dict[str, EventKind]
    periods: tuple[str, ...] = ()        # empty: any short text is a valid period
    values: tuple[int, ...] = (1,)       # sizes a scoring event may have (basketball: 1, 2, 3)
    uses_clock: bool = True
    all_kinds: dict[str, EventKind] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "all_kinds", {**self.kinds, PERIOD: EventKind("Period", needs_team=False)})

    def validate(self, kind: str, team_side: Optional[str], value: int, period: Optional[str],
                 has_player: bool) -> None:
        """Raise ValueError with a message for the scorer if the event doesn't fit these rules.

        `team_side` is "home", "away" or None (the caller has already checked the team plays here).
        """
        spec = self.all_kinds.get(kind)
        if spec is None:
            raise ValueError(f"'{kind}' isn't an event in {self.key}. Use one of: {', '.join(self.all_kinds)}")
        if spec.needs_team and team_side is None:
            raise ValueError(f"Choose the team for '{spec.label}'")
        if not spec.needs_team and team_side is not None:
            raise ValueError(f"'{spec.label}' doesn't belong to a team")
        if has_player and not spec.allows_player:
            raise ValueError(f"'{spec.label}' doesn't take a player")
        allowed = spec.values or self.values
        if spec.scores and value not in allowed:
            raise ValueError(f"A {spec.label.lower()} is worth {' or '.join(map(str, allowed))}")
        if kind == PERIOD:
            if not period or not period.strip():
                raise ValueError("Give the period's name")
            if self.periods and period not in self.periods:
                raise ValueError(f"Periods in {self.key}: {', '.join(self.periods)}")

    def score(self, events: Iterable[tuple[str, Optional[str], int]]) -> tuple[int, int]:
        """(home, away) from (kind, team_side, value) of the events that aren't voided."""
        home = away = 0
        for kind, side, value in events:
            spec = self.all_kinds.get(kind)
            if spec is None or not spec.scores or side is None:
                continue
            to_home = (side == "home") != spec.for_opponent
            if to_home:
                home += value
            else:
                away += value
        return home, away

    def describe(self) -> dict:
        """What the scorer console needs to draw its buttons."""
        return {
            "key": self.key,
            "score_unit": self.score_unit,
            "uses_clock": self.uses_clock,
            "periods": list(self.periods),
            "values": list(self.values),
            "kinds": [
                {"kind": k, "label": s.label, "needs_team": s.needs_team, "allows_player": s.allows_player,
                 "scores": s.scores, "for_opponent": s.for_opponent, "values": list(s.values),
                 "legal_ball": s.legal_ball, "wicket": s.wicket}
                for k, s in self.all_kinds.items()
            ],
        }


FOOTBALL = SportRules(
    key="football",
    score_unit="goals",
    kinds={
        "goal": EventKind("Goal", allows_player=True, scores=True),
        # team = the team of the player who put it in their own net; the goal counts for the other side
        "own_goal": EventKind("Own goal", allows_player=True, scores=True, for_opponent=True),
        "yellow": EventKind("Yellow card", allows_player=True),
        "red": EventKind("Red card", allows_player=True),
    },
    periods=("1st half", "Half-time", "2nd half", "Extra time", "Penalties", "Full-time"),
)

ESPORTS = SportRules(
    key="esports",
    score_unit="maps",
    kinds={"map_win": EventKind("Map won", scores=True)},
    uses_clock=False,
)


def points_rules(values: tuple[int, ...]) -> SportRules:
    return SportRules(
        key="points",
        score_unit="points",
        kinds={"point": EventKind("Point", allows_player=True, scores=True)},
        values=values,
    )


BASKETBALL = points_rules((1, 2, 3))
POINTS = points_rules((1,))

# The team on every cricket event is the batting side. A no-ball's value is 1 plus the runs off
# the bat; a wide's is 1 plus any runs run. Byes include leg byes.
CRICKET_RULES = SportRules(
    key="cricket",
    score_unit="runs",
    kinds={
        "run": EventKind("Runs", scores=True, legal_ball=True, values=(0, 1, 2, 3, 4, 5, 6)),
        "wide": EventKind("Wide", scores=True, values=(1, 2, 3, 4, 5)),
        "no_ball": EventKind("No-ball", scores=True, values=(1, 2, 3, 4, 5, 6, 7)),
        "bye": EventKind("Byes", scores=True, legal_ball=True, values=(1, 2, 3, 4)),
        "wicket": EventKind("Wicket", legal_ball=True, wicket=True),
    },
    periods=("1st innings", "Innings break", "2nd innings"),
    uses_clock=False,
)
FIRST_INNINGS, INNINGS_BREAK, SECOND_INNINGS = CRICKET_RULES.periods

GOAL_GAMES = {"football", "efootball", "fifa"}


CRICKET = "cricket"
DEFAULT_OVERS = 20
CRICKET_POINTS = (2, 1, 0)  # win, tie / no result, loss


def is_cricket(sport: str | None) -> bool:
    return (sport or "").strip().lower() == CRICKET


def rules_for(sport: str, category: str) -> Optional[SportRules]:
    sport = (sport or "").strip().lower()
    if sport == CRICKET:
        return CRICKET_RULES
    if sport in GOAL_GAMES:
        return FOOTBALL
    if category == "esports":
        return ESPORTS
    if sport == "basketball":
        return BASKETBALL
    return POINTS
