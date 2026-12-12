"""Add extra demo accounts for trying every feature by hand. Safe on a real database.

Run from the backend folder:  python -m app.demo_users

Unlike `app.seed`, this deletes nothing: it only creates accounts whose email and username are not
taken yet, so it can be run again at any time. Password for all: arena123 (development only; the
command refuses to run with ARENAHUB_ENV=production).

The accounts are "fresh": captains have no teams and players are on no team, so you can walk through
creating teams, inviting players, creating tournaments, registering, reviewing, scoring and streaming.
"""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .config import get_settings
from .database import SessionLocal
from .models import Role, User
from .security import hash_password

PASSWORD = "arena123"

# (name, username, email, role, what to try with it)
ACCOUNTS: list[tuple[str, str, str, Role, str]] = [
    ("Demo Admin Two", "admin2", "admin2@arenahub.dev", Role.admin, "change roles, disable/enable accounts"),
    ("Sports Club", "sportsclub", "org.sports@arenahub.dev", Role.organizer, "create a football tournament, review teams, fixtures"),
    ("Esports Society", "esports", "org.esports@arenahub.dev", Role.organizer, "create an esports tournament; can't manage other organizers' ones"),
    ("Referee Rahim", "ref_rahim", "scorer.rahim@arenahub.dev", Role.scorer, "assigned matches, enter results, go live from the studio"),
    ("Referee Karim", "ref_karim", "scorer.karim@arenahub.dev", Role.scorer, "check that unassigned matches are refused"),
    ("Tanvir Captain", "tanvir_cap", "captain.tanvir@arenahub.dev", Role.captain, "create a reusable team, invite players, register"),
    ("Nusrat Captain", "nusrat_cap", "captain.nusrat@arenahub.dev", Role.captain, "second team for the same tournament"),
    ("Fahim Captain", "fahim_cap", "captain.fahim@arenahub.dev", Role.captain, "esports team; request-changes flow"),
    ("Arif Hossain", "arif", "player.arif@arenahub.dev", Role.player, "accept / decline team invitations"),
    ("Sadia Islam", "sadia", "player.sadia@arenahub.dev", Role.player, "player page and schedule"),
    ("Imran Ahmed", "imran", "player.imran@arenahub.dev", Role.player, ""),
    ("Mitu Akter", "mitu", "player.mitu@arenahub.dev", Role.player, ""),
    ("Rakib Hasan", "rakib", "player.rakib@arenahub.dev", Role.player, ""),
    ("Jannat Ara", "jannat", "player.jannat@arenahub.dev", Role.player, ""),
    ("Shakil Khan", "shakil", "player.shakil@arenahub.dev", Role.player, ""),
    ("Priya Das", "priya", "player.priya@arenahub.dev", Role.player, ""),
    ("Fan One", "fan1", "fan1@arenahub.dev", Role.viewer, "watch streams; becomes a player after accepting an invite"),
    ("Fan Two", "fan2", "fan2@arenahub.dev", Role.viewer, "notifications, permission pages"),
]


def run(db: Session) -> list[tuple[str, str, Role, bool]]:
    """Create missing accounts. Returns (email, username, role, created) for each entry."""
    hashed = hash_password(PASSWORD)
    report = []
    for name, username, email, role, _ in ACCOUNTS:
        taken = db.scalar(select(User.id).where(or_(User.email == email, User.username == username)))
        if taken is None:
            db.add(User(name=name, username=username, email=email, password_hash=hashed, role=role))
        report.append((email, username, role, taken is None))
    db.commit()
    return report


def main() -> None:
    if get_settings().env == "production":
        raise SystemExit("Refusing to add demo accounts with a known password in production.")
    with SessionLocal() as db:
        report = run(db)
    width = max(len(e) for e, *_ in report)
    for (email, username, role, created), (*_, hint) in zip(report, ACCOUNTS):
        status = "added " if created else "exists"
        print(f"{status}  {email:<{width}}  @{username:<11} {role.value:<9} {hint}")
    print(f"\nPassword for all: {PASSWORD}")


if __name__ == "__main__":
    main()
