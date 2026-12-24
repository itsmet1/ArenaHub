"""Make an existing account an admin: the way to get the first admin on a new site.

Sign up on the site first, then from the backend folder (or in the api container):
    python -m app.make_admin you@example.edu
    docker compose -f docker-compose.prod.yml exec api python -m app.make_admin you@example.edu

The change goes into the audit log with no actor ("system"). Further roles are handed out from
the admin pages.
"""
import sys

from sqlalchemy import func, select

from .database import SessionLocal
from .models import Role, User
from .services.audit import audit
from .services.notifications import notify


def make_admin(email: str, session_factory=SessionLocal) -> str:
    with session_factory() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
        if user is None:
            raise SystemExit(f"No account with the email {email}. Sign up on the site first.")
        if user.role == Role.admin:
            return f"{user.name} (@{user.username}) is already an admin."
        audit(db, None, "user.role_changed", f"{user.name} (@{user.username}): {user.role.value} → admin (from the server)",
              entity="user", entity_id=user.id, before={"role": user.role}, after={"role": Role.admin})
        user.role = Role.admin
        notify(db, user.id, "role_changed", "Your role is now admin.")
        db.commit()
        return f"{user.name} (@{user.username}) is now an admin."


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m app.make_admin <email>")
    print(make_admin(sys.argv[1]))
