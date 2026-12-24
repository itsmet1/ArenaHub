"""Who may see a tournament, and hiding one.

Drafts and tournaments hidden by an admin are seen only by their organizer and admins: everyone
else (visitors, captains, players, assigned scorers, followers) gets "not found", and the
tournament sends nobody its news while hidden.
"""
from ..models import Role, Tournament, TournamentStatus, User


def is_hidden(t: Tournament) -> bool:
    return t.hidden_at is not None


def is_public(t: Tournament) -> bool:
    return t.status != TournamentStatus.draft and not is_hidden(t)


def can_view(user: User | None, t: Tournament | None) -> bool:
    if t is None:
        return False
    if is_public(t):
        return True
    return user is not None and (user.role == Role.admin or user.id == t.organizer_id)
