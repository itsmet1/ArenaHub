"""Real-time signals over /api/v1/ws: who may subscribe to what, and that commits push events."""
import asyncio

import pytest

from app.main import app, publish_status_changes
from app.realtime import hub
from app.services.media import LiveStatus, get_media
from conftest import create_tournament, open_registration, players
from test_streaming import FakeMedia, make

API = "/api/v1"


def token(headers: dict) -> str:
    return headers["Authorization"].removeprefix("Bearer ")


class connect:
    """Open the socket and, with headers, authenticate the way the app does (first message)."""

    def __init__(self, client, headers: dict | None = None):
        self.cm = client.websocket_connect(f"{API}/ws")
        self.headers = headers

    def __enter__(self):
        ws = self.cm.__enter__()
        if self.headers:
            ws.send_json({"action": "auth", "token": token(self.headers)})
            assert ws.receive_json()["type"] == "authed"
        return ws

    def __exit__(self, *exc):
        return self.cm.__exit__(*exc)


def subscribe(ws, topic: str) -> dict:
    ws.send_json({"action": "subscribe", "topic": topic})
    return ws.receive_json()


def my_id(client, headers) -> int:
    return client.get(f"{API}/auth/me", headers=headers).json()["id"]


@pytest.fixture
def media():
    fake = FakeMedia()
    app.dependency_overrides[get_media] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_media, None)


def test_ping(client):
    with connect(client) as ws:
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_own_notifications_are_pushed(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    team = client.post(f"{API}/tournaments/{t['id']}/teams", json={"name": "Alpha", "players": players(3)},
                       headers=users["cap1"]).json()
    topic = f"user:{my_id(client, users['cap1'])}"
    with connect(client, users["cap1"]) as ws:
        assert subscribe(ws, topic) == {"type": "subscribed", "topic": topic}
        r = client.post(f"{API}/teams/{team['id']}/review", json={"decision": "approved"}, headers=users["org"])
        assert r.status_code == 200
        assert ws.receive_json() == {"topic": topic, "type": "changed"}


def test_cannot_listen_to_someone_elses_notifications(client, users):
    topic = f"user:{my_id(client, users['cap1'])}"
    with connect(client, users["cap2"]) as ws:
        assert subscribe(ws, topic)["type"] == "error"
    with connect(client) as ws:  # anonymous
        assert subscribe(ws, topic)["type"] == "error"
    with connect(client, {"Authorization": "Bearer not-a-jwt"}) as ws:
        assert subscribe(ws, topic)["type"] == "error"
    assert hub.subscriber_count(topic) == 0


def test_draft_tournaments_only_for_organizer_and_admin(client, users):
    t = create_tournament(client, users["org"])
    topic = f"tournament:{t['id']}"
    for who in ["viewer", "org2", None]:
        with connect(client, users[who] if who else None) as ws:
            assert subscribe(ws, topic)["type"] == "error", who
    for who in ["org", "admin"]:
        with connect(client, users[who]) as ws:
            assert subscribe(ws, topic)["type"] == "subscribed", who

    open_registration(client, users["org"], t["id"])
    with connect(client) as ws:
        assert subscribe(ws, topic)["type"] == "subscribed"
        client.post(f"{API}/tournaments/{t['id']}/teams", json={"name": "Alpha", "players": players(3)},
                    headers=users["cap1"])
        assert ws.receive_json() == {"topic": topic, "type": "changed"}


@pytest.mark.parametrize("topic", ["tournament:999", "tournament:abc", "channel:nope", "bogus", ""])
def test_unknown_topics_are_refused(client, users, topic):
    with connect(client, users["admin"]) as ws:
        assert subscribe(ws, topic)["type"] == "error"


def test_channel_changes_are_pushed(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    with connect(client) as ws:
        assert subscribe(ws, f"channel:{slug}")["type"] == "subscribed"
        assert subscribe(ws, "channels")["type"] == "subscribed"
        r = client.patch(f"{API}/channels/{slug}", json={"home_score": 2}, headers=users["org"])
        assert r.status_code == 200
        events = {(e["topic"], e["type"]) for e in (ws.receive_json(), ws.receive_json())}
        assert events == {(f"channel:{slug}", "changed"), ("channels", "changed")}
        ws.send_json({"action": "unsubscribe", "topic": f"channel:{slug}"})
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        assert hub.subscriber_count(f"channel:{slug}") == 0
    assert hub.subscriber_count("channels") == 0  # dropped on disconnect


def test_failed_requests_publish_nothing(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    topic = f"tournament:{t['id']}"
    with connect(client) as ws:
        subscribe(ws, topic)
        # Rejected (squad too small): nothing committed, so no event; the pong arrives first.
        r = client.post(f"{API}/tournaments/{t['id']}/teams", json={"name": "Tiny", "players": players(1)},
                        headers=users["cap1"])
        assert r.status_code in (400, 422)
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}


class Recorder:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


def test_stream_status_changes_are_published():
    rec = Recorder()
    hub.subscribe("channel:final", rec)
    hub.subscribe("channels", rec)
    try:
        async def run():
            last = await publish_status_changes({"live/final": LiveStatus(live=True, viewers=1)}, {})
            assert rec.sent == [{"topic": "channel:final", "type": "status"}, {"topic": "channels", "type": "status"}]
            rec.sent.clear()
            last = await publish_status_changes({"live/final": LiveStatus(live=True, viewers=1)}, last)
            assert rec.sent == []  # nothing changed
            await publish_status_changes({}, last)  # went offline
            assert {"topic": "channel:final", "type": "status"} in rec.sent

        asyncio.run(run())
    finally:
        hub.drop(rec)


def test_reauth_drops_the_previous_users_topics(client, users):
    topic = f"user:{my_id(client, users['cap1'])}"
    with connect(client, users["cap1"]) as ws:
        assert subscribe(ws, topic)["type"] == "subscribed"
        ws.send_json({"action": "auth", "token": None})  # signed out
        assert ws.receive_json() == {"type": "authed", "signed_in": False}
        assert hub.subscriber_count(topic) == 0
        assert subscribe(ws, topic)["type"] == "error"
        ws.send_json({"action": "auth", "token": token(users["cap1"])})
        assert ws.receive_json() == {"type": "authed", "signed_in": True}
        assert subscribe(ws, topic)["type"] == "subscribed"


def test_token_in_url_is_ignored(client, users):
    topic = f"user:{my_id(client, users['cap1'])}"
    with client.websocket_connect(f"{API}/ws?token={token(users['cap1'])}") as ws:
        assert subscribe(ws, topic)["type"] == "error"
