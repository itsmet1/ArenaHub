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
