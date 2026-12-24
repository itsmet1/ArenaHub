"""Streams linked to fixtures: who may link, what the overlay shows, and cleanup."""
import pytest

from app.main import app
from app.services.media import get_media
from conftest import setup_with_teams
from test_streaming import FakeMedia, make

API = "/api/v1"


@pytest.fixture
def media():
    fake = FakeMedia()
    app.dependency_overrides[get_media] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_media, None)


@pytest.fixture
def fixture_matches(client, users):
    tid, _ = setup_with_teams(client, users, 4)
    r = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code in (200, 201), r.text
    # Semi-finals first, then the final (teams still TBD; it can be linked ahead of time).
    return tid, [m for m in r.json() if not m["is_bye"]]


def link(client, headers, slug, match_id):
    return client.patch(f"{API}/channels/{slug}", json={"match_id": match_id}, headers=headers)


def test_organizer_links_a_match_and_overlay_follows_it(client, users, media, fixture_matches):
    tid, matches = fixture_matches
    m = matches[0]
    slug = make(client, users["org"])["channel"]["slug"]

    r = link(client, users["org"], slug, m["id"])
    assert r.status_code == 200, r.text
    ch = r.json()
    assert ch["match"]["id"] == m["id"] and ch["match"]["tournament_id"] == tid
    board = ch["scoreboard"]
    assert (board["home_team"], board["away_team"]) == (m["home_team"]["name"], m["away_team"]["name"])
    assert board["official"] is False

    # Live score typed in the studio is shown until the result is confirmed...
    client.patch(f"{API}/channels/{slug}", json={"home_score": 1}, headers=users["org"])
    assert client.get(f"{API}/channels/{slug}").json()["scoreboard"]["home_score"] == 1

    # ...then the official result wins.
    r = client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 3, "away_score": 2}, headers=users["org"])
    assert r.status_code == 200, r.text
    board = client.get(f"{API}/channels/{slug}").json()["scoreboard"]
    assert (board["home_score"], board["away_score"], board["official"]) == (3, 2, True)

    # Unlink: back to the studio's own overlay.
    r = link(client, users["org"], slug, None)
    assert r.json()["match"] is None
    assert r.json()["scoreboard"]["home_team"] == "CS Dept"


def test_streams_listed_per_tournament(client, users, media, fixture_matches):
    tid, matches = fixture_matches
    linked = make(client, users["org"], title="Semi one")["channel"]["slug"]
    make(client, users["org"], title="Unrelated")
    link(client, users["org"], linked, matches[0]["id"])
    items = client.get(f"{API}/channels?tournament_id={tid}").json()["items"]
    assert [c["slug"] for c in items] == [linked]
    assert client.get(f"{API}/channels?tournament_id=999").json()["items"] == []


def test_only_organizer_scorer_or_admin_may_link(client, users, media, fixture_matches):
    _, matches = fixture_matches
    m = matches[0]
    other = make(client, users["org2"])["channel"]["slug"]
    assert link(client, users["org2"], other, m["id"]).status_code == 403

    scorer_ch = make(client, users["scorer"])["channel"]["slug"]
    assert link(client, users["scorer"], scorer_ch, m["id"]).status_code == 403
    scorer_id = client.get(f"{API}/auth/me", headers=users["scorer"]).json()["id"]
    client.patch(f"{API}/matches/{m['id']}", json={"scorer_id": scorer_id}, headers=users["org"])
    assert link(client, users["scorer"], scorer_ch, m["id"]).status_code == 200

    # Admins may link anything; nobody can link a match that doesn't exist.
    assert link(client, users["admin"], other, m["id"]).status_code == 200
    assert link(client, users["admin"], other, 9999).status_code == 404


def test_linkable_matches(client, users, media, fixture_matches):
    _, matches = fixture_matches
    ids = {m["id"] for m in matches}
    assert {m["id"] for m in client.get(f"{API}/channels/linkable-matches", headers=users["org"]).json()} == ids
    assert client.get(f"{API}/channels/linkable-matches", headers=users["org2"]).json() == []
    assert client.get(f"{API}/channels/linkable-matches", headers=users["scorer"]).json() == []
    assert client.get(f"{API}/channels/linkable-matches", headers=users["viewer"]).status_code == 403

    client.post(f"{API}/matches/{matches[0]['id']}/result", json={"home_score": 1, "away_score": 0},
                headers=users["org"])
    left = {m["id"] for m in client.get(f"{API}/channels/linkable-matches", headers=users["org"]).json()}
    assert left == ids - {matches[0]["id"]}  # already played


def test_create_with_a_match(client, users, media, fixture_matches):
    _, matches = fixture_matches
    r = client.post(f"{API}/channels", json={"title": "Final cam", "match_id": matches[1]["id"]}, headers=users["org"])
    assert r.status_code == 201, r.text
    assert r.json()["channel"]["match"]["id"] == matches[1]["id"]
    r = client.post(f"{API}/channels", json={"title": "Not mine", "match_id": matches[1]["id"]}, headers=users["org2"])
    assert r.status_code == 403


def test_resetting_fixtures_unlinks_streams(client, users, media, fixture_matches):
    tid, matches = fixture_matches
    slug = make(client, users["org"])["channel"]["slug"]
    link(client, users["org"], slug, matches[0]["id"])
    assert client.delete(f"{API}/tournaments/{tid}/fixtures", headers=users["org"]).status_code == 204
    ch = client.get(f"{API}/channels/{slug}").json()
    assert ch["match"] is None and ch["scoreboard"]["home_team"] == "CS Dept"
