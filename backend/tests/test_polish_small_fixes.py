"""Login rate limiting and time-zone aware kick-off times."""
from conftest import setup_with_teams

from app.services.rate_limit import SlidingWindowLimiter

API = "/api/v1"


def bad_login(client, email="org@t.dev"):
    return client.post(f"{API}/auth/login", json={"email": email, "password": "wrong-password"})


def test_repeated_wrong_passwords_are_throttled(client, users):
    for _ in range(5):
        assert bad_login(client).status_code == 401
    r = bad_login(client)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert "Too many failed sign-in attempts" in r.json()["detail"]
    # even the right password waits until the window passes: the attacker can't tell
    ok = client.post(f"{API}/auth/login", json={"email": "org@t.dev", "password": "secret1"})
    assert ok.status_code == 429
    # other accounts are unaffected
    assert client.post(f"{API}/auth/login", json={"email": "admin@t.dev", "password": "secret1"}).status_code == 200


def test_successful_login_resets_the_failure_count(client, users):
    for _ in range(4):
        bad_login(client)
    assert client.post(f"{API}/auth/login", json={"email": "org@t.dev", "password": "secret1"}).status_code == 200
    for _ in range(4):
        assert bad_login(client).status_code == 401  # counting starts again


def test_limiter_window_expires():
    now = [0.0]
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    limiter.hit("k")
    limiter.hit("k")
    assert limiter.retry_after("k") == 61
    now[0] = 59
    assert limiter.retry_after("k") is not None
    now[0] = 60
    assert limiter.retry_after("k") is None


def test_kickoff_requires_a_time_zone_and_is_normalized(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    match = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    url = f"{API}/matches/{match['id']}"

    assert client.patch(url, json={"scheduled_at": "2026-12-16 15:00"}, headers=users["org"]).status_code == 422
    assert client.patch(url, json={"scheduled_at": "next friday"}, headers=users["org"]).status_code == 422

    r = client.patch(url, json={"scheduled_at": "2026-12-16T15:00:00+06:00"}, headers=users["org"])
    assert r.status_code == 200
    assert r.json()["scheduled_at"] == "2026-12-16T15:00+06:00"

    captain_note = client.get(f"{API}/notifications", headers=users["cap1"]).json()[0]
    assert captain_note["type"] == "time_changed"
    assert "Wed 16 Dec 2026, 15:00 (UTC+06:00)" in captain_note["message"]

    assert client.patch(url, json={"scheduled_at": None}, headers=users["org"]).json()["scheduled_at"] is None


def test_limiter_forgets_keys_once_their_window_passes():
    now = [0.0]
    limiter = SlidingWindowLimiter(limit=5, window_seconds=60, clock=lambda: now[0])
    for i in range(100):
        assert limiter.retry_after(f"made-up-{i}@x.dev") is None  # checking never stores a key
    assert limiter.tracked_keys() == 0

    for i in range(100):
        limiter.hit(f"made-up-{i}@x.dev")
    assert limiter.tracked_keys() == 100
    now[0] = 61
    limiter.hit("fresh@x.dev")  # the next hit after a full window sweeps the expired keys
    assert limiter.tracked_keys() == 1


def test_blocked_client_does_not_add_accounts_to_memory(client, users, monkeypatch):
    from app.routers import auth as auth_router
    small = SlidingWindowLimiter(limit=3, window_seconds=900)
    monkeypatch.setattr(auth_router, "login_failures_per_client", small)
    for i in range(3):
        assert bad_login(client, f"random-{i}@x.dev").status_code == 401
    before = auth_router.login_failures_per_account.tracked_keys()
    for i in range(3, 50):
        assert bad_login(client, f"random-{i}@x.dev").status_code == 429
    assert auth_router.login_failures_per_account.tracked_keys() == before


def captain_notes(client, users):
    return [n for n in client.get(f"{API}/notifications", headers=users["cap1"]).json() if n["type"] == "time_changed"]


def test_editing_only_the_venue_does_not_announce_a_new_time(client, users):
    from conftest import TestSession
    from app.models import Match

    tid, _ = setup_with_teams(client, users, 2)
    match = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    url = f"{API}/matches/{match['id']}"

    client.patch(url, json={"scheduled_at": "2026-12-16T15:00+06:00"}, headers=users["org"])
    assert len(captain_notes(client, users)) == 1
    # the form resends the same moment, written from a browser in another time zone
    r = client.patch(url, json={"scheduled_at": "2026-12-16T10:00+01:00", "venue": "Field 2"}, headers=users["org"])
    assert r.status_code == 200 and r.json()["venue"] == "Field 2"
    assert len(captain_notes(client, users)) == 1

    # an older row stored without an offset, re-sent with one: same wall-clock time, no notice
    db = TestSession()
    db.get(Match, match["id"]).scheduled_at = "2026-12-16 15:00"
    db.commit()
    db.close()
    client.patch(url, json={"scheduled_at": "2026-12-16T15:00+06:00", "venue": "Field 3"}, headers=users["org"])
    assert len(captain_notes(client, users)) == 1

    # a real change is still announced
    client.patch(url, json={"scheduled_at": "2026-12-16T17:00+06:00"}, headers=users["org"])
    assert len(captain_notes(client, users)) == 2
