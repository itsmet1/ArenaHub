"""Moderation step 1: the audit log records who changed what, and who may read it."""
from conftest import create_tournament, open_registration, players, setup_with_teams
from test_live_scoring import live_setup, post, user_id
from test_stream_stop import scorer_stream
from test_streaming import media  # noqa: F401  (a fixture)

API = "/api/v1"


def log(client, users, who="admin", **params):
    r = client.get(f"{API}/admin/audit-log", params=params, headers=users[who])
    assert r.status_code == 200, r.text
    return r.json()


def actions(client, users, **params):
    return [e["action"] for e in log(client, users, **params)]


def test_a_tournaments_life_is_recorded(client, users):
    t = create_tournament(client, users["org"], name="Audit Cup", fmt="league")
    tid = t["id"]
    created = log(client, users)[0]
    assert created["action"] == "tournament.created" and created["summary"] == "Created Audit Cup"
    assert created["actor"]["username"] == "org" and created["tournament"] == {"id": tid, "name": "Audit Cup"}
    assert created["after"]["name"] == "Audit Cup" and created["before"] is None

    client.patch(f"{API}/tournaments/{tid}", json={"venue": "Main field", "max_teams": 8}, headers=users["org"])
    updated = log(client, users)[0]
    # max_teams didn't change, so only the venue is recorded
    assert (updated["action"], updated["before"], updated["after"]) == ("tournament.updated", {"venue": None}, {"venue": "Main field"})

    open_registration(client, users["org"], tid)
    status = log(client, users)[0]
    assert status["summary"] == "Audit Cup: draft → registration open"
    assert (status["before"], status["after"]) == ({"status": "draft"}, {"status": "registration_open"})

    team = client.post(f"{API}/tournaments/{tid}/teams", json={"name": "Alpha", "players": players(3)},
                       headers=users["cap1"]).json()
    client.post(f"{API}/teams/{team['id']}/review", json={"decision": "changes_requested", "note": "Add a keeper"},
                headers=users["org"])
    review = log(client, users)[0]
    assert review["action"] == "team.reviewed" and review["entity"] == "team" and review["entity_id"] == team["id"]
    assert review["after"] == {"status": "changes_requested", "note": "Add a keeper"}
    assert review["before"] == {"status": "pending", "note": None}


def test_fixtures_results_and_corrections(client, users):
    tid, teams = setup_with_teams(client, users, 2)
    client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert log(client, users)[0]["after"]["matches"] == 1
    client.delete(f"{API}/tournaments/{tid}/fixtures", headers=users["org"])
    assert log(client, users)[0]["action"] == "fixtures.reset"
    m = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]

    scorer = user_id("scorer@t.dev")
    client.patch(f"{API}/matches/{m['id']}", json={"scheduled_at": "2027-01-05T15:00+06:00", "scorer_id": scorer},
                 headers=users["org"])
    moved = log(client, users)[0]
    assert moved["action"] == "match.updated"
    assert moved["after"] == {"scheduled_at": "2027-01-05T15:00+06:00", "scorer_id": scorer}
    assert moved["before"] == {"scheduled_at": None, "scorer_id": None}
    # The same kick-off written in another time zone isn't a change.
    client.patch(f"{API}/matches/{m['id']}", json={"scheduled_at": "2027-01-05T09:00+00:00"}, headers=users["org"])
    assert log(client, users)[0]["id"] == moved["id"]

    client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 2, "away_score": 1}, headers=users["scorer"])
    entered = log(client, users)[0]
    assert entered["action"] == "match.result_entered" and entered["actor"]["username"] == "scorer"
    assert entered["summary"] == "Team 1 v Team 2 (Spring Cup): result entered, 2–1"
    assert entered["before"]["status"] == "scheduled" and entered["after"]["winner_team_id"] == teams[0]

    client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 0, "away_score": 1}, headers=users["org"])
    corrected = log(client, users)[0]
    assert corrected["action"] == "match.result_corrected"
    assert corrected["summary"] == "Team 1 v Team 2 (Spring Cup): result corrected, 2–1 → 0–1"
    assert (corrected["before"]["home_score"], corrected["after"]["home_score"]) == (2, 0)


def test_a_live_match_logs_only_its_confirmed_result(client, users):
    tid, matches = live_setup(client, users)
    mid = matches[0]["id"]
    home = matches[0]["home_team"]["id"]
    before = len(log(client, users))
    post(client, users, mid, "start")
    post(client, users, mid, "events", kind="goal", team_id=home, client_id="g1")
    post(client, users, mid, "finish")
    assert len(log(client, users)) == before  # live events live in match_events, not here
    post(client, users, mid, "confirm", who="org")
    confirmed = log(client, users)[0]
    assert confirmed["action"] == "match.result_confirmed" and confirmed["summary"].endswith("result confirmed, 1–0")
    assert confirmed["before"]["status"] == "finished" and confirmed["after"]["status"] == "completed"


def test_cricket_results_read_as_runs_and_wickets(client, users):
    tid, _ = setup_with_teams(client, users, 2, fmt="league", sport="cricket", overs_per_innings=20)
    m = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    card = {"home_score": 150, "home_wickets": 6, "home_overs": "20", "away_score": 120, "away_wickets": 10,
            "away_overs": "18.2", "batted_first_team_id": m["home_team"]["id"]}
    assert client.post(f"{API}/matches/{m['id']}/result", json=card, headers=users["org"]).status_code == 200
    assert log(client, users)[0]["summary"].endswith("result entered, 150/6 v 120/10")
    client.post(f"{API}/matches/{m['id']}/result", json={"no_result": True}, headers=users["org"])
    assert log(client, users)[0]["summary"].endswith("result corrected, 150/6 v 120/10 → no result")


def test_user_admin_is_recorded(client, users):
    viewer = user_id("viewer@t.dev")
    client.patch(f"{API}/users/{viewer}/role", json={"role": "scorer"}, headers=users["admin"])
    client.patch(f"{API}/users/{viewer}/role", json={"role": "scorer"}, headers=users["admin"])  # no change
    client.patch(f"{API}/users/{viewer}/active", params={"active": False}, headers=users["admin"])
    got = log(client, users, action="user")
    assert [e["action"] for e in got] == ["user.disabled", "user.role_changed"]
    assert got[1]["summary"] == "viewer (@viewer): viewer → scorer"
    assert got[1]["tournament"] is None and got[0]["after"] == {"is_active": False}


def test_stopping_a_stream_is_filed_under_its_tournament(client, users, media):
    tid, matches = live_setup(client, users)
    ch = scorer_stream(client, users, matches[0]["id"])
    client.post(f"{API}/channels/{ch['slug']}/stop", headers=users["org"])
    client.post(f"{API}/channels/{ch['slug']}/stop", headers=users["org"])  # already stopped
    client.post(f"{API}/channels/{ch['slug']}/resume", headers=users["scorer"])
    assert actions(client, users, tournament_id=tid)[:2] == ["channel.resumed", "channel.stopped"]
    assert actions(client, users, action="channel") == ["channel.resumed", "channel.stopped"]


def test_refused_changes_leave_no_entry(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    before = len(log(client, users, limit=100))
    assert client.patch(f"{API}/tournaments/{tid}", json={"venue": "X"}, headers=users["org2"]).status_code == 403
    assert client.patch(f"{API}/tournaments/{tid}/status", json={"status": "draft"}, headers=users["org"]).status_code == 400
    assert client.delete(f"{API}/tournaments/{tid}", headers=users["org"]).status_code == 400
    m = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    r = client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 1, "away_score": 1}, headers=users["org"])
    assert r.status_code == 400  # a knockout draw needs a winner
    assert len(log(client, users, limit=100)) == before + 1  # just the fixtures


def test_a_deleted_draft_keeps_its_entries(client, users):
    t = create_tournament(client, users["org"], name="Gone Cup")
    client.delete(f"{API}/tournaments/{t['id']}", headers=users["org"])
    deleted = log(client, users)[0]
    assert deleted["action"] == "tournament.deleted" and deleted["summary"] == "Deleted the draft Gone Cup"
    assert deleted["entity_id"] == t["id"] and deleted["tournament"] is None
    assert log(client, users)[1]["action"] == "tournament.created"


def test_who_may_read_the_log(client, users):
    t = create_tournament(client, users["org"])
    for who in ("org", "viewer", "scorer", "cap1"):
        assert client.get(f"{API}/admin/audit-log", headers=users[who]).status_code == 403, who
    assert client.get(f"{API}/admin/audit-log").status_code == 401

    url = f"{API}/tournaments/{t['id']}/audit-log"
    assert [e["action"] for e in client.get(url, headers=users["org"]).json()] == ["tournament.created"]
    assert client.get(url, headers=users["admin"]).status_code == 200
    for who in ("org2", "viewer", "cap1"):  # still a draft: to them it doesn't exist
        assert client.get(url, headers=users[who]).status_code == 404, who
    assert client.get(url).status_code == 401


def test_an_organizer_sees_only_their_tournaments_history(client, users):
    mine = create_tournament(client, users["org"], name="Mine")
    create_tournament(client, users["org2"], name="Theirs")
    got = client.get(f"{API}/tournaments/{mine['id']}/audit-log", headers=users["org"]).json()
    assert [e["summary"] for e in got] == ["Created Mine"]


def test_paging_and_filters(client, users):
    t = create_tournament(client, users["org"], name="Paged Cup")
    for venue in ("A", "B", "C", "D"):
        client.patch(f"{API}/tournaments/{t['id']}", json={"venue": venue}, headers=users["org"])
    create_tournament(client, users["org2"], name="Other Cup")

    first = log(client, users, tournament_id=t["id"], limit=2)
    assert [e["after"] for e in first] == [{"venue": "D"}, {"venue": "C"}]
    rest = log(client, users, tournament_id=t["id"], limit=10, before_id=first[-1]["id"])
    assert [e["action"] for e in rest] == ["tournament.updated", "tournament.updated", "tournament.created"]

    org2 = user_id("org2@t.dev")
    assert [e["summary"] for e in log(client, users, actor_id=org2)] == ["Created Other Cup"]
    assert len(log(client, users, action="tournament.updated")) == 4
    assert len(log(client, users, action="tournament")) == 6
    assert log(client, users, action="tournament.up") == []  # a prefix must be a whole part
    assert client.get(f"{API}/admin/audit-log", params={"limit": 500}, headers=users["admin"]).status_code == 422
