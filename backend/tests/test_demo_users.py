"""app.demo_users only adds missing accounts and can be run repeatedly."""
from sqlalchemy import func, select

from app import demo_users
from app.models import Role, User
from conftest import TestSession, make_user


def test_adds_accounts_once_and_keeps_existing_ones(client):
    make_user("fan1@arenahub.dev", Role.captain, name="Already here")  # same email as a demo account
    with TestSession() as db:
        first = demo_users.run(db)
        assert sum(created for *_, created in first) == len(demo_users.ACCOUNTS) - 1
        again = demo_users.run(db)
        assert not any(created for *_, created in again)
        assert db.scalar(select(func.count(User.id))) == len(demo_users.ACCOUNTS)
        kept = db.scalar(select(User).where(User.email == "fan1@arenahub.dev"))
        assert kept.role == Role.captain and kept.name == "Already here"

    r = client.post("/api/v1/auth/login", json={"email": "captain.tanvir@arenahub.dev", "password": "arena123"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "captain"
