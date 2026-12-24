"""Refresh-token sessions and password resets."""
from datetime import datetime, timedelta, timezone

import pytest
from conftest import TestSession

from app.config import get_settings
from app.models import PasswordResetToken, RefreshToken
from app.routers import auth as auth_router
from app.services import sessions
from app.services.sessions import COOKIE_NAME

API = "/api/v1"


def sign_in(client, email="org@t.dev", password="secret1"):
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.cookies.get(COOKIE_NAME)


def refresh_with(client, raw):
    client.cookies.clear()
    return client.post(f"{API}/auth/refresh", headers={"Cookie": f"{COOKIE_NAME}={raw}"})


@pytest.fixture
def sent(monkeypatch):
    """Capture password-reset emails instead of sending them."""
    mails = []
    monkeypatch.setattr(auth_router, "send_password_reset",
                        lambda to, name, link, minutes: mails.append({"to": to, "link": link}))
    return mails


def test_login_sets_a_protected_refresh_cookie(client, users):
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": "org@t.dev", "password": "secret1"})
    cookie = r.headers["set-cookie"]
    assert f"{COOKIE_NAME}=" in cookie
    assert "HttpOnly" in cookie and "Path=/api/v1/auth" in cookie and "samesite=lax" in cookie.lower()
    assert get_settings().access_token_minutes <= 30  # access tokens are short-lived now


def test_refresh_rotates_and_returns_a_working_access_token(client, users):
    first = sign_in(client)
    r = refresh_with(client, first)
    assert r.status_code == 200
    second = r.cookies.get(COOKIE_NAME)
    assert second and second != first
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["email"] == "org@t.dev"
    assert refresh_with(client, second).status_code == 200


def test_two_tabs_refreshing_together_are_not_logged_out(client, users):
    raw = sign_in(client)
    assert refresh_with(client, raw).status_code == 200
    assert refresh_with(client, raw).status_code == 200  # same token again within the grace window


def test_replaying_an_old_token_ends_the_whole_session(client, users, monkeypatch):
    first = sign_in(client)
    second = refresh_with(client, first).cookies.get(COOKIE_NAME)
    monkeypatch.setattr(sessions, "ROTATION_GRACE", timedelta(0))  # as if the grace window passed
    assert refresh_with(client, first).status_code == 401  # replay detected
    assert refresh_with(client, second).status_code == 401  # ...and the live token died with it


def test_logout_revokes_the_session(client, users):
    raw = sign_in(client)
    client.cookies.clear()
    r = client.post(f"{API}/auth/logout", headers={"Cookie": f"{COOKIE_NAME}={raw}"})
    assert r.status_code == 204
    assert refresh_with(client, raw).status_code == 401


def test_refresh_refused_for_disabled_or_expired(client, users):
    raw = sign_in(client, "scorer@t.dev")
    me = client.get(f"{API}/auth/me", headers=users["scorer"]).json()
    client.patch(f"{API}/users/{me['id']}/active?active=false", headers=users["admin"])
    assert refresh_with(client, raw).status_code == 401

    raw = sign_in(client, "viewer@t.dev")
    db = TestSession()
    for row in db.query(RefreshToken).all():
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert refresh_with(client, raw).status_code == 401
    assert refresh_with(client, None or "not-a-token").status_code == 401


def test_password_reset_flow(client, users, sent):
    old_session = sign_in(client, "cap1@t.dev")
    r = client.post(f"{API}/auth/forgot-password", json={"email": "cap1@t.dev"})
    assert r.status_code == 202
    assert len(sent) == 1 and sent[0]["to"] == "cap1@t.dev"
    token = sent[0]["link"].split("token=", 1)[1]
    assert sent[0]["link"].startswith(get_settings().app_base_url)

    assert client.post(f"{API}/auth/reset-password", json={"token": token, "password": "brand-new-pw"}).status_code == 204
    assert client.post(f"{API}/auth/login", json={"email": "cap1@t.dev", "password": "secret1"}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": "cap1@t.dev", "password": "brand-new-pw"}).status_code == 200
    # the link works once, and every earlier session is signed out
    assert client.post(f"{API}/auth/reset-password", json={"token": token, "password": "another-pw"}).status_code == 400
    assert refresh_with(client, old_session).status_code == 401


def test_forgot_password_does_not_reveal_accounts(client, users, sent):
    known = client.post(f"{API}/auth/forgot-password", json={"email": "cap1@t.dev"})
    unknown = client.post(f"{API}/auth/forgot-password", json={"email": "nobody@t.dev"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert [m["to"] for m in sent] == ["cap1@t.dev"]


def test_reset_links_expire_and_inboxes_are_not_flooded(client, users, sent):
    for _ in range(5):
        client.post(f"{API}/auth/forgot-password", json={"email": "cap2@t.dev"})
    assert len(sent) == 3  # per-email limit; the response stays the same

    db = TestSession()
    for row in db.query(PasswordResetToken).all():
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    token = sent[0]["link"].split("token=", 1)[1]
    r = client.post(f"{API}/auth/reset-password", json={"token": token, "password": "brand-new-pw"})
    assert r.status_code == 400 and "expired" in r.json()["detail"]


def test_using_one_reset_link_cancels_the_older_ones(client, users, sent):
    for _ in range(2):
        client.post(f"{API}/auth/forgot-password", json={"email": "cap1@t.dev"})
    first, second = (m["link"].split("token=", 1)[1] for m in sent)

    assert client.post(f"{API}/auth/reset-password", json={"token": second, "password": "owner-new-pw"}).status_code == 204
    # whoever holds the earlier email can no longer take the account over
    r = client.post(f"{API}/auth/reset-password", json={"token": first, "password": "attacker-pw"})
    assert r.status_code == 400
    assert client.post(f"{API}/auth/login", json={"email": "cap1@t.dev", "password": "owner-new-pw"}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": "cap1@t.dev", "password": "attacker-pw"}).status_code == 401
