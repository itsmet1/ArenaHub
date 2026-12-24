import os

# Use a separate, in-memory database for tests
os.environ["ARENAHUB_DATABASE_URL"] = "sqlite://"
os.environ["ARENAHUB_ENV"] = "test"
os.environ["ARENAHUB_BCRYPT_ROUNDS"] = "4"  # fast hashing for tests only

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import database
from app.database import Base, get_db
from app.main import app
from app.models import Role, User
from app.security import hash_password

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def reset_rate_limits():
    from app.services.rate_limit import ALL_LIMITERS

    for limiter in ALL_LIMITERS:
        limiter.reset()
    yield


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def make_user(email: str, role: Role, name: str | None = None) -> None:
    db = TestSession()
    username = (name or email.split("@")[0]).lower().replace(" ", "_")
    db.add(User(name=name or email.split("@")[0], username=username, email=email,
                password_hash=hash_password("secret1"), role=role))
    db.commit()
    db.close()


def login(client, email: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "secret1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def users(client):
    """Creates one user per role and returns their auth headers."""
    make_user("admin@t.dev", Role.admin)
    make_user("org@t.dev", Role.organizer)
    make_user("org2@t.dev", Role.organizer)
    make_user("scorer@t.dev", Role.scorer)
    make_user("scorer2@t.dev", Role.scorer)
    make_user("viewer@t.dev", Role.viewer)
    for i in range(1, 9):
        make_user(f"cap{i}@t.dev", Role.captain)
    headers = {k: login(client, f"{k}@t.dev")
               for k in ["admin", "org", "org2", "scorer", "scorer2", "viewer"]}
    headers.update({f"cap{i}": login(client, f"cap{i}@t.dev") for i in range(1, 9)})
    return headers


def players(n: int) -> list[dict]:
    return [{"name": f"Player {i}", "jersey_number": i} for i in range(1, n + 1)]


def create_tournament(client, headers, fmt="knockout", **extra) -> dict:
    body = {"name": "Spring Cup", "sport": "football", "format": fmt,
            "max_teams": 8, "min_squad": 2, "max_squad": 10}
    body.update(extra)
    r = client.post("/api/v1/tournaments", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def open_registration(client, headers, tid):
    r = client.patch(f"/api/v1/tournaments/{tid}/status", json={"status": "registration_open"},
                     headers=headers)
    assert r.status_code == 200, r.text


def close_registration(client, headers, tid):
    r = client.patch(f"/api/v1/tournaments/{tid}/status", json={"status": "registration_closed"},
                     headers=headers)
    assert r.status_code == 200, r.text


def setup_with_teams(client, users, n_teams: int, fmt="knockout", **extra) -> tuple[int, list[int]]:
    """Organizer creates a tournament, n captains register, all get approved, registration closes."""
    t = create_tournament(client, users["org"], fmt=fmt, **extra)
    open_registration(client, users["org"], t["id"])
    team_ids = []
    for i in range(1, n_teams + 1):
        r = client.post(f"/api/v1/tournaments/{t['id']}/teams",
                        json={"name": f"Team {i}", "players": players(3)}, headers=users[f"cap{i}"])
        assert r.status_code == 201, r.text
        team_ids.append(r.json()["id"])
        r = client.post(f"/api/v1/teams/{team_ids[-1]}/review", json={"decision": "approved"},
                        headers=users["org"])
        assert r.status_code == 200, r.text
    close_registration(client, users["org"], t["id"])
    return t["id"], team_ids
