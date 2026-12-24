"""Net run rate (NRR) for cricket league tables.

    NRR = runs scored / overs faced  -  runs conceded / overs bowled

Two rules make it easy to get wrong:

- Overs are counted in balls: 18.3 overs is 18 overs and 3 balls = 111 balls = 18.5 overs,
  not 18.3. Everything here works in balls and divides by 6 at the end.
- A side bowled out (10 wickets) counts as having faced its full quota of overs, however early
  it was bowled out. The bowling side's overs bowled are counted the same way.

Matches with no result, and matches whose overs were never entered, are left out.
"""
from dataclasses import dataclass

BALLS_PER_OVER = 6
ALL_OUT = 10


def balls_from_overs(overs: str | float | int) -> int:
    """"18.3" (18 overs, 3 balls) -> 111. Raises ValueError for e.g. "18.6" or "-1"."""
    text = str(overs).strip()
    whole, _, part = text.partition(".")
    if not whole.isdigit() or (part and not part.isdigit()) or len(part) > 1:
        raise ValueError(f"'{overs}' isn't a number of overs like 18.3")
    balls = int(part or 0)
    if balls >= BALLS_PER_OVER:
        raise ValueError(f"'{overs}': an over has 6 balls, so the part after the dot is 0 to 5")
    return int(whole) * BALLS_PER_OVER + balls


def overs_from_balls(balls: int) -> str:
    """111 -> "18.3", the way scorecards write it."""
    return f"{balls // BALLS_PER_OVER}.{balls % BALLS_PER_OVER}"


@dataclass(frozen=True)
class Innings:
    runs: int
    wickets: int
    balls: int  # legal deliveries faced


def counted_balls(innings: Innings, quota_balls: int) -> int:
    """Balls that count towards NRR: the full quota when the side was bowled out."""
    return quota_balls if innings.wickets >= ALL_OUT else innings.balls


@dataclass
class RunRate:
    runs_for: int = 0
    balls_faced: int = 0
    runs_against: int = 0
    balls_bowled: int = 0

    def add(self, batting: Innings, bowling: Innings, quota_balls: int) -> None:
        """Add one match: `batting` is this team's innings, `bowling` the opponent's."""
        self.runs_for += batting.runs
        self.balls_faced += counted_balls(batting, quota_balls)
        self.runs_against += bowling.runs
        self.balls_bowled += counted_balls(bowling, quota_balls)

    @property
    def nrr(self) -> float | None:
        if not self.balls_faced or not self.balls_bowled:
            return None
        return (self.runs_for * BALLS_PER_OVER / self.balls_faced
                - self.runs_against * BALLS_PER_OVER / self.balls_bowled)
