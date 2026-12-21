"""Sprint 4, step 6: stopping a stream, and the notices when a scorer finishes a match."""
from test_live_scoring import live_setup, post
from test_streaming import auth, make, media  # noqa: F401  (media is a fixture)

API = "/api/v1"


def scorer_stream(client, users, match_id) -> dict:
    """A channel owned by the match's scorer, showing that match."""
    ch = make(client, users["scorer"])["channel"]
    r = client.patch(f"{API}/channels/{ch['slug']}", json={"match_id": match_id}, headers=users["scorer"])
    assert r.status_code == 200, r.text
    key = client.get(f"{API}/channels/{ch['slug']}/ingest", headers=users["scorer"]).json()["stream_key"]
    return {**ch, "key": key}


def test_stopping_disconnects_the_encoder_and_blocks_it_until_resumed(client, users, media):
    _, matches = live_setup(client, users)
    ch = scorer_stream(client, users, matches[0]["id"])
    path = f"live/{ch['slug']}"
    assert auth(client, path=path, query=f"key={ch['key']}").status_code == 204

    r = client.post(f"{API}/channels/{ch['slug']}/stop", headers=users["scorer"])
    assert r.status_code == 200, r.text
    assert r.json()["kicked"] is True and r.json()["channel"]["stopped_at"]
    assert media.kicked == [path]
    # the same key can't reconnect, but viewers and replays still work
    assert auth(client, path=path, query=f"key={ch['key']}").status_code == 401
    assert client.post(f"{API}/media/auth", json={"action": "read", "protocol": "webrtc", "path": path}).status_code == 204

    r = client.post(f"{API}/channels/{ch['slug']}/resume", headers=users["scorer"])
    assert r.status_code == 200 and r.json()["stopped_at"] is None
    assert auth(client, path=path, query=f"key={ch['key']}").status_code == 204


def test_the_fixtures_organizer_may_stop_but_not_resume(client, users, media):
    _, matches = live_setup(client, users)
    ch = scorer_stream(client, users, matches[0]["id"])
    url = f"{API}/channels/{ch['slug']}"
    assert client.get(url, headers=users["org"]).json()["can_stop"] is True
    assert client.get(url, headers=users["viewer"]).json()["can_stop"] is False
    assert client.post(f"{url}/stop").status_code == 401
    for who in ("viewer", "org2", "cap1"):
        assert client.post(f"{url}/stop", headers=users[who]).status_code == 403, who
    assert client.post(f"{url}/stop", headers=users["org"]).status_code == 200
    assert client.post(f"{url}/resume", headers=users["org"]).status_code == 403
    assert client.post(f"{url}/resume", headers=users["admin"]).status_code == 200


def test_stop_holds_even_when_the_media_server_is_down(client, users, media):
    media.kick_result = None
    ch = make(client, users["org"])["channel"]
    r = client.post(f"{API}/channels/{ch['slug']}/stop", headers=users["org"])
    assert r.status_code == 200 and r.json()["kicked"] is None
    key = client.get(f"{API}/channels/{ch['slug']}/ingest", headers=users["org"]).json()["stream_key"]
    assert auth(client, path=f"live/{ch['slug']}", query=f"key={key}").status_code == 401


def test_finishing_tells_the_captains_and_the_organizer(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    post(client, users, m["id"], "finish")
    for who in ("cap1", "cap2", "org"):
        notes = [n for n in client.get(f"{API}/notifications", headers=users[who]).json() if n["type"] == "match_finished"]
        assert len(notes) == 1, who
        assert notes[0]["link"] == f"/matches/{m['id']}"
    org_note = next(n for n in client.get(f"{API}/notifications", headers=users["org"]).json() if n["type"] == "match_finished")
    assert "confirm" in org_note["message"]


def test_organizer_finishing_their_own_match_gets_no_reminder(client, users):
    _, matches = live_setup(client, users)
    mid = matches[0]["id"]
    post(client, users, mid, "start", who="org")
    post(client, users, mid, "finish", who="org")
    assert not [n for n in client.get(f"{API}/notifications", headers=users["org"]).json() if n["type"] == "match_finished"]
