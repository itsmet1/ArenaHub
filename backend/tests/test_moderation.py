"""Moderation step 2: admins hide a tournament; only its organizer and admins see it until unhidden."""
from conftest import TestSession, create_tournament, open_registration
from test_live_scoring import live_setup, post
from test_stream_stop import scorer_stream
from test_streaming import media  # noqa: F401  (a fixture)

from app.models import User
from app.routers.ws import may_subscribe

API = "/api/v1"
REASON = "Spam: not a real tournament."


def hide(client, users, tid, reason=REASON, who="admin"):
    return client.post(f"{API}/admin/tournaments/{tid}/hide", json={"reason": reason}, headers=users[who])


def unhide(client, users, tid, who="admin"):
    return client.post(f"{API}/admin/tournaments/{tid}/unhide", headers=users[who])


def notes(client, headers, type_=None):
    got = client.get(f"{API}/notifications", headers=headers).json()
    return [n for n in got if type_ is None or n["type"] == type_]


def subscribe_ok(topic: str, email: str | None) -> bool:
    db = TestSession()
    user = db.query(User).filter_by(email=email).one() if email else None
    return may_subscribe(db, topic, user)


def test_only_admins_hide_and_they_must_say_why(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    for who in ("org", "viewer", "scorer", "cap1"):
        assert hide(client, users, t["id"], who=who).status_code == 403, who
    assert client.post(f"{API}/admin/tournaments/{t['id']}/hide", json={"reason": REASON}).status_code == 401
    for bad in ("", "spam", "   a   b   ", "x" * 301):
        assert hide(client, users, t["id"], reason=bad).status_code == 422, bad
    assert hide(client, users, 9999).status_code == 404
    assert unhide(client, users, t["id"]).status_code == 409  # not hidden

    r = hide(client, users, t["id"], reason="  Spam:   not a real   tournament.  ")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hidden_reason"] == REASON and body["hidden_at"] and body["hidden_by"]["username"] == "admin"
    assert hide(client, users, t["id"]).status_code == 409  # already hidden


def test_the_organizer_is_told_and_the_log_records_it(client, users):
    t = create_tournament(client, users["org"], name="Spam Cup")
    open_registration(client, users["org"], t["id"])
    hide(client, users, t["id"])
    told = notes(client, users["org"], "tournament_hidden")[0]
    assert told["message"] == ("An admin hid Spam Cup: Spam: not a real tournament. "
                               "Only you and the admins can see it until it's unhidden.")
    assert told["link"] == f"/tournaments/{t['id']}"
    # The organizer still sees it, with the reason.
    mine = client.get(f"{API}/tournaments/{t['id']}", headers=users["org"]).json()
    assert mine["hidden_reason"] == REASON

    unhide(client, users, t["id"])
    assert notes(client, users["org"], "tournament_unhidden")[0]["message"] == "Spam Cup is visible again."
    log = client.get(f"{API}/admin/audit-log", params={"tournament_id": t["id"]}, headers=users["admin"]).json()
    assert [e["action"] for e in log[:2]] == ["tournament.unhidden", "tournament.hidden"]
    assert log[1]["summary"] == f"Hid Spam Cup: {REASON}" and log[1]["after"]["reason"] == REASON
    assert log[0]["before"] == {"hidden": True, "reason": REASON}
    back = client.get(f"{API}/tournaments/{t['id']}").json()
    assert back["hidden_at"] is None and back["hidden_reason"] is None and back["hidden_by"] is None


def test_a_hidden_tournament_disappears_for_everyone_else(client, users, media):
    tid, matches = live_setup(client, users, fmt="league")  # Team 1 (cap1) v Team 2 (cap2), scorer assigned
    m = matches[0]
    team_id = m["home_team"]["id"]
    client.put(f"{API}/tournaments/{tid}/follow", headers=users["viewer"])
    ch = scorer_stream(client, users, m["id"])
    hide(client, users, tid)

    urls = [f"/tournaments/{tid}", f"/tournaments/{tid}/teams", f"/tournaments/{tid}/matches",
            f"/tournaments/{tid}/standings", f"/tournaments/{tid}/stats", f"/matches/{m['id']}"]
    for who in (None, "viewer", "cap1", "scorer", "org2"):
        headers = users[who] if who else {}
        for url in urls:
            assert client.get(API + url, headers=headers).status_code == 404, (who, url)
        names = [t["name"] for t in client.get(f"{API}/tournaments", headers=headers).json()]
        assert "Spring Cup" not in names, who
    for who in ("org", "admin"):
        for url in urls:
            assert client.get(API + url, headers=users[who]).status_code == 200, (who, url)
        assert "Spring Cup" in [t["name"] for t in client.get(f"{API}/tournaments", headers=users[who]).json()]

    # Followers: not in their list, can't follow or unfollow it while hidden.
    assert client.get(f"{API}/tournaments?following=true", headers=users["viewer"]).json() == []
    assert client.put(f"{API}/tournaments/{tid}/follow", headers=users["cap2"]).status_code == 404
    assert client.put(f"{API}/tournaments/{tid}/follow", headers=users["org"]).status_code == 400

    # Its teams: the captain still sees their own team; others don't.
    assert client.get(f"{API}/teams/{team_id}", headers=users["cap1"]).status_code == 200
    assert client.get(f"{API}/teams/{team_id}", headers=users["viewer"]).status_code == 404

    # The assigned scorer loses the match until it's unhidden: to them it doesn't exist.
    assert client.get(f"{API}/matches/assigned", headers=users["scorer"]).json() == []
    assert post(client, users, m["id"], "start").status_code == 404
    r = client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 1, "away_score": 0}, headers=users["scorer"])
    assert r.status_code == 404
    assert client.get(f"{API}/channels/linkable-matches", headers=users["scorer"]).json() == []

    # Live updates: only the organizer and admins may subscribe.
    for topic in (f"tournament:{tid}", f"match:{m['id']}"):
        assert not subscribe_ok(topic, None)
        assert not subscribe_ok(topic, "viewer@t.dev") and not subscribe_ok(topic, "scorer@t.dev")
        assert subscribe_ok(topic, "org@t.dev") and subscribe_ok(topic, "admin@t.dev")

    # The linked stream keeps playing without the fixture (the overlay shows what the studio typed).
    public = client.get(f"{API}/channels/{ch['slug']}").json()
    assert public["match"] is None and public["scoreboard"]["home_team"] == "CS Dept"
    assert client.get(f"{API}/channels/{ch['slug']}", headers=users["org"]).json()["match"]["id"] == m["id"]
    listed = client.get(f"{API}/channels", params={"tournament_id": tid}).json()["items"]
    assert all(c["match"] is None for c in listed)


def test_a_hidden_tournament_sends_nobody_its_news(client, users):
    tid, matches = live_setup(client, users, fmt="league")
    m = matches[0]
    client.put(f"{API}/tournaments/{tid}/follow", headers=users["viewer"])
    hide(client, users, tid)
    before = {who: len(notes(client, users[who])) for who in ("viewer", "cap1", "cap2", "scorer2")}

    # The organizer keeps working: a new kick-off, another scorer, the result.
    client.patch(f"{API}/matches/{m['id']}", json={"scheduled_at": "2027-01-05T15:00+06:00"}, headers=users["org"])
    scorer2 = client.get(f"{API}/users?role=scorer", headers=users["org"]).json()[1]["id"]
    assert client.patch(f"{API}/matches/{m['id']}", json={"scorer_id": scorer2}, headers=users["org"]).status_code == 200
    r = client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 2, "away_score": 0}, headers=users["org"])
    assert r.status_code == 200, r.text
    after = {who: len(notes(client, users[who])) for who in before}
    assert after == before


def test_unhiding_brings_everything_back(client, users):
    tid, matches = live_setup(client, users, fmt="league")
    m = matches[0]
    client.put(f"{API}/tournaments/{tid}/follow", headers=users["viewer"])
    hide(client, users, tid)
    assert unhide(client, users, tid).status_code == 200

    assert client.get(f"{API}/tournaments/{tid}").status_code == 200
    assert client.get(f"{API}/tournaments?following=true", headers=users["viewer"]).json()[0]["id"] == tid
    assert [x["id"] for x in client.get(f"{API}/matches/assigned", headers=users["scorer"]).json()] == [m["id"]]
    assert subscribe_ok(f"tournament:{tid}", None)
    assert post(client, users, m["id"], "start").status_code == 200
    assert notes(client, users["viewer"], "match_live")  # news flows again


def test_admins_list_every_tournament(client, users):
    create_tournament(client, users["org"], name="Quiet Draft")
    spam = create_tournament(client, users["org2"], name="Free Prizes Cup")
    open_registration(client, users["org2"], spam["id"])
    real = create_tournament(client, users["org"], name="Campus Cup")
    open_registration(client, users["org"], real["id"])
    hide(client, users, spam["id"])

    def names(**params):
        r = client.get(f"{API}/admin/tournaments", params=params, headers=users["admin"])
        assert r.status_code == 200, r.text
        return [t["name"] for t in r.json()]

    assert names() == ["Campus Cup", "Free Prizes Cup", "Quiet Draft"]
    assert names(hidden=True) == ["Free Prizes Cup"]
    assert names(hidden=False) == ["Campus Cup", "Quiet Draft"]
    assert names(q="  prizes ") == ["Free Prizes Cup"]
    for who in ("org", "viewer"):
        assert client.get(f"{API}/admin/tournaments", headers=users[who]).status_code == 403
