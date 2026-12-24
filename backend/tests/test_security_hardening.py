"""Sprint 6 security pass: response headers, write limits, body-size cap and production settings."""
import pytest
from conftest import create_tournament
from pydantic import ValidationError

from app.config import Settings, get_settings

API = "/api/v1"
TOURNAMENT = {"name": "Limit Cup", "sport": "football", "format": "knockout",
              "max_teams": 8, "min_squad": 2, "max_squad": 10}


@pytest.fixture
def limits(monkeypatch):
    """Shrink a setting for one test: limits(write_limit_per_minute=3)."""
    def set_(**values):
        for name, value in values.items():
            monkeypatch.setattr(get_settings(), name, value)
    return set_


def test_api_responses_carry_security_headers(client):
    r = client.get(f"{API}/tournaments")
    assert r.status_code == 200
    h = r.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert "camera=()" in h["permissions-policy"]
    assert h["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert h["cache-control"] == "no-store"
    assert "strict-transport-security" not in h  # only in production, behind HTTPS


def test_errors_carry_the_headers_too(client):
    r = client.get(f"{API}/tournaments/999999")
    assert r.status_code == 404
    assert r.headers["x-content-type-options"] == "nosniff"


def test_api_docs_page_still_loads_its_scripts(client):
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"


def test_hsts_in_production(client, limits):
    limits(env="production")
    assert client.get(f"{API}/tournaments").headers["strict-transport-security"].startswith("max-age=")


def test_writes_are_limited_per_user(client, users, limits):
    limits(write_limit_per_minute=3)
    for _ in range(3):
        assert client.post(f"{API}/tournaments", json=TOURNAMENT, headers=users["org"]).status_code == 201
    r = client.post(f"{API}/tournaments", json=TOURNAMENT, headers=users["org"])
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert "Too many requests" in r.json()["detail"]
    # Someone else's budget is untouched, and reading is never limited.
    assert client.post(f"{API}/tournaments", json=TOURNAMENT, headers=users["org2"]).status_code == 201
    assert client.get(f"{API}/tournaments", headers=users["org"]).status_code == 200


def test_live_scoring_has_its_own_bigger_budget(client, users, limits):
    limits(write_limit_per_minute=100, live_write_limit_per_minute=2)
    for _ in range(2):  # no such match, but the attempt still counts
        assert client.post(f"{API}/matches/999/events", json={}, headers=users["scorer"]).status_code != 429
    assert client.post(f"{API}/matches/999/events", json={}, headers=users["scorer"]).status_code == 429
    assert client.post(f"{API}/matches/999/events/1/undo", headers=users["scorer"]).status_code == 429
    assert client.post(f"{API}/matches/999/clock", json={}, headers=users["scorer"]).status_code == 429
    # Other writes by the same scorer use the ordinary budget.
    assert client.patch(f"{API}/matches/999", json={}, headers=users["scorer"]).status_code != 429


def test_live_scoring_does_not_use_up_the_ordinary_budget(client, users, limits):
    limits(write_limit_per_minute=2, live_write_limit_per_minute=100)
    for _ in range(5):
        assert client.post(f"{API}/matches/999/events", json={}, headers=users["org"]).status_code != 429
    assert client.post(f"{API}/tournaments", json=TOURNAMENT, headers=users["org"]).status_code == 201


def test_visitors_are_limited_by_address(client, limits):
    limits(guest_write_limit_per_minute=2)
    assert client.post(f"{API}/tournaments", json=TOURNAMENT).status_code == 401
    # A forged or expired token counts as a visitor, not as a user with a fresh budget.
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.post(f"{API}/tournaments", json=TOURNAMENT, headers=bad).status_code == 401
    assert client.post(f"{API}/tournaments", json=TOURNAMENT).status_code == 429


def test_sign_in_and_media_auth_keep_their_own_limits(client, users, limits):
    limits(guest_write_limit_per_minute=1)
    for _ in range(3):
        r = client.post(f"{API}/auth/login", json={"email": "viewer@t.dev", "password": "secret1"})
        assert r.status_code == 200
    for _ in range(3):
        assert client.post(f"{API}/media/auth", json={}).status_code != 429


def test_a_429_can_be_read_by_the_web_app(client, users, limits):
    limits(write_limit_per_minute=1)
    origin = get_settings().cors_origins[0]
    assert client.post(f"{API}/tournaments", json=TOURNAMENT, headers=users["org"]).status_code == 201
    r = client.post(f"{API}/tournaments", json=TOURNAMENT, headers={**users["org"], "Origin": origin})
    assert r.status_code == 429
    assert r.headers["access-control-allow-origin"] == origin
    assert r.headers["x-content-type-options"] == "nosniff"


def test_oversized_bodies_are_refused(client, users, limits):
    limits(max_body_bytes=200)
    big = {**TOURNAMENT, "description": "x" * 500}
    r = client.post(f"{API}/tournaments", json=big, headers=users["org"])
    assert r.status_code == 413
    assert r.json()["detail"] == "Request body is too large."
    # Small requests are fine.
    assert create_tournament(client, users["org"])["id"]


def test_oversized_bodies_without_a_length_are_refused(client, users, limits):
    limits(max_body_bytes=200)

    def chunks():  # sent chunked, with no Content-Length header
        yield b'{"name": "'
        yield b"x" * 500
        yield b'"}'

    headers = {**users["org"], "Content-Type": "application/json"}
    r = client.post(f"{API}/tournaments", content=chunks(), headers=headers)
    assert r.status_code == 413


def test_cors_wildcard_is_refused():
    with pytest.raises(ValidationError, match="not allowed"):
        Settings(cors_origins=["*"])


@pytest.mark.parametrize("override, message", [
    ({"cors_origins": ["http://arena.example"]}, "CORS_ORIGINS must use https"),
    ({"app_base_url": "http://arena.example"}, "APP_BASE_URL must use https"),
])
def test_production_needs_https_addresses(override, message):
    good = {"env": "production", "secret_key": "x" * 40,
            "cors_origins": ["https://arena.example"], "app_base_url": "https://arena.example"}
    assert Settings(**good).env == "production"
    with pytest.raises(ValidationError, match=message):
        Settings(**{**good, **override})
