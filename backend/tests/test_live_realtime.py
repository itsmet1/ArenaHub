"""Sprint 4, step 3: live score changes reach match pages and stream overlays over the WebSocket."""
from datetime import timedelta


from test_live_scoring import event, live_setup, post
from test_realtime import connect, media, subscribe  # noqa: F401  (media is a fixture)
from test_streaming import make

from app.services import scoring

API = "/api/v1"


def linked_channel(client, users, match_id) -> str:
    slug = make(client, users["org"])["channel"]["slug"]
    r = client.patch(f"{API}/channels/{slug}", json={"match_id": match_id}, headers=users["org"])
    assert r.status_code == 200, r.text
    return slug


def receive(ws, n: int) -> set[tuple[str, str]]:
    return {(e["topic"], e["type"]) for e in (ws.receive_json() for _ in range(n))}


def test_anyone_can_follow_a_published_match(client, users):
    _, matches = live_setup(client, users)
    with connect(client) as ws:
        assert subscribe(ws, f"match:{matches[0]['id']}")["type"] == "subscribed"
        assert subscribe(ws, "match:999999")["type"] == "error"
        assert subscribe(ws, "match:abc")["type"] == "error"




def test_a_goal_reaches_the_match_page_and_every_linked_stream(client, users, media):
    _, matches = live_setup(client, users)
    m = matches[0]
    slug = linked_channel(client, users, m["id"])
    post(client, users, m["id"], "start")
    with connect(client) as ws:
        for topic in (f"match:{m['id']}", f"channel:{slug}", "channels"):
            assert subscribe(ws, topic)["type"] == "subscribed"
        assert event(client, users, m["id"], kind="goal", team_id=m["home_team"]["id"]).status_code == 201
        assert receive(ws, 3) == {(f"match:{m['id']}", "changed"), (f"channel:{slug}", "changed"), ("channels", "changed")}


def test_a_refused_event_publishes_nothing(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    with connect(client) as ws:
        subscribe(ws, f"match:{m['id']}")
        assert event(client, users, m["id"], kind="touchdown", team_id=m["home_team"]["id"]).status_code == 400
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}  # nothing was queued before the pong


def test_overlay_follows_the_live_match_then_the_official_result(client, users, media, monkeypatch):
    _, matches = live_setup(client, users)
    m = matches[0]
    home = m["home_team"]["id"]
    slug = linked_channel(client, users, m["id"])
    client.patch(f"{API}/channels/{slug}", json={"home_score": 7, "clock_label": "typed"}, headers=users["org"])

    def board():
        return client.get(f"{API}/channels/{slug}").json()["scoreboard"]

    assert (board()["source"], board()["home_score"]) == ("studio", 7)

    post(client, users, m["id"], "start")
    t0 = scoring._now()
    monkeypatch.setattr(scoring, "_now", lambda: t0)
    post(client, users, m["id"], "clock", action="start")
    event(client, users, m["id"], kind="period", period="1st half")
    event(client, users, m["id"], kind="goal", team_id=home)
    monkeypatch.setattr(scoring, "_now", lambda: t0 + timedelta(minutes=10))
    b = board()
    assert (b["source"], b["home_score"], b["away_score"], b["official"]) == ("live", 1, 0, False)
    assert (b["period"], b["clock"], b["clock_running"], b["clock_seconds"]) == ("1st half", "1st half", True, 600)
    assert b["home_team"] == m["home_team"]["name"]

    post(client, users, m["id"], "finish")
    b = board()
    assert (b["source"], b["clock_running"], b["clock_seconds"]) == ("live", False, 600)

    post(client, users, m["id"], "confirm", who="org")
    b = board()
    assert (b["source"], b["official"], b["home_score"]) == ("official", True, 1)
    assert b["clock_seconds"] is None


def test_esports_overlay_has_no_clock(client, users, media):
    _, matches = live_setup(client, users, category="esports", sport="valorant")
    m = matches[0]
    slug = linked_channel(client, users, m["id"])
    post(client, users, m["id"], "start")
    event(client, users, m["id"], kind="period", period="Map 2")
    b = client.get(f"{API}/channels/{slug}").json()["scoreboard"]
    assert (b["source"], b["clock"], b["clock_seconds"]) == ("live", "Map 2", None)
