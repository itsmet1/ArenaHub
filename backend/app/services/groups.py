"""Groups format: round-robin groups, then a knockout between the teams that go through.

Step 1 holds the settings rules; the draw and the bracket build on them.
"""
from ..models import Tournament, TournamentFormat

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
