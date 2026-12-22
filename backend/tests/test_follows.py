"""Following tournaments: following, counts and the followed list (step 1); what followers are told (step 2)."""
from sqlalchemy import func, select

from conftest import TestSession, create_tournament, open_registration, players, setup_with_teams
from test_group_results import play_groups
from app.models import TournamentFollow


def follow(client, headers, tid, method="put"):
    return getattr(client, method)(f"/api/v1/tournaments/{tid}/follow", headers=headers)


def open_tournament(client, users, **extra):
    t = create_tournament(client, users["org"], **extra)
    open_registration(client, users["org"], t["id"])
    return t["id"]


def follow_rows():
    with TestSession() as db:
        return db.scalar(select(func.count()).select_from(TournamentFollow))


def test_follow_and_unfollow(client, users):
    tid = open_tournament(client, users)
    r = follow(client, users["viewer"], tid)
    assert r.status_code == 200, r.text
    assert (r.json()["following"], r.json()["followers"]) == (True, 1)
    r = follow(client, users["viewer"], tid, "delete")
    assert r.status_code == 200, r.text
    assert (r.json()["following"], r.json()["followers"]) == (False, 0)


def test_following_twice_keeps_one_row(client, users):
    tid = open_tournament(client, users)
    for _ in range(2):
        assert follow(client, users["viewer"], tid).json()["followers"] == 1
    assert follow_rows() == 1
    for _ in range(2):  # unfollowing when not following is fine too
        r = follow(client, users["viewer"], tid, "delete")
        assert r.status_code == 200 and r.json()["followers"] == 0


def test_any_role_can_follow(client, users):
    tid = open_tournament(client, users)
    for who in ("viewer", "cap1", "scorer", "org2", "org", "admin"):
        assert follow(client, users[who], tid).status_code == 200, who
    assert follow(client, users["viewer"], tid).json()["followers"] == 6


def test_signed_out_cannot_follow(client, users):
    tid = open_tournament(client, users)
    assert client.put(f"/api/v1/tournaments/{tid}/follow").status_code == 401
    assert client.delete(f"/api/v1/tournaments/{tid}/follow").status_code == 401
    assert client.get("/api/v1/tournaments?following=true").status_code == 401


def test_drafts_cannot_be_followed(client, users):
    t = create_tournament(client, users["org"])
    assert follow(client, users["viewer"], t["id"]).status_code == 404
    assert follow(client, users["viewer"], t["id"], "delete").status_code == 404
    r = follow(client, users["org"], t["id"])
    assert r.status_code == 400 and "before following" in r.text
    assert follow(client, users["viewer"], 9999).status_code == 404


def test_counts_on_list_and_detail(client, users):
    a = open_tournament(client, users, name="Alpha Cup")
    b = open_tournament(client, users, name="Beta Cup")
    for who in ("viewer", "cap1", "cap2"):
        follow(client, users[who], a)
    follow(client, users["cap1"], b)

    def by_name(headers=None):
        return {t["name"]: (t["followers"], t["following"])
                for t in client.get("/api/v1/tournaments", headers=headers).json()}

    assert by_name(users["viewer"]) == {"Alpha Cup": (3, True), "Beta Cup": (1, False)}
    assert by_name(users["cap1"]) == {"Alpha Cup": (3, True), "Beta Cup": (1, True)}
    assert by_name() == {"Alpha Cup": (3, False), "Beta Cup": (1, False)}
    detail = client.get(f"/api/v1/tournaments/{b}", headers=users["cap1"]).json()
    assert (detail["followers"], detail["following"]) == (1, True)
    # Organizer views see the count too, and stay correct after an update.
    r = client.patch(f"/api/v1/tournaments/{a}", json={"venue": "Main field"}, headers=users["org"])
    assert (r.json()["followers"], r.json()["following"]) == (3, False)


def test_following_filter_lists_only_what_you_follow(client, users):
    a = open_tournament(client, users, name="Alpha Cup")
    open_tournament(client, users, name="Beta Cup")
    follow(client, users["viewer"], a)
    r = client.get("/api/v1/tournaments?following=true", headers=users["viewer"])
    assert [t["name"] for t in r.json()] == ["Alpha Cup"]
    assert client.get("/api/v1/tournaments?following=true", headers=users["cap1"]).json() == []


def test_follows_keep_working_as_the_tournament_moves_on(client, users):
    tid = open_tournament(client, users)
    follow(client, users["viewer"], tid)
    r = client.patch(f"/api/v1/tournaments/{tid}/status", json={"status": "registration_closed"},
                     headers=users["org"])
    assert r.json()["followers"] == 1
    assert follow(client, users["viewer"], tid, "delete").json()["followers"] == 0


def test_deleting_a_tournament_removes_its_follows(client, users):
    # Only drafts can be deleted and drafts can't be followed, so add the row directly.
    t = create_tournament(client, users["org"])
    with TestSession() as db:
        db.add(TournamentFollow(user_id=1, tournament_id=t["id"]))
        db.commit()
    assert client.delete(f"/api/v1/tournaments/{t['id']}", headers=users["org"]).status_code == 204
    assert follow_rows() == 0


# ---------- What followers are told ----------
API = "/api/v1"


def notes(client, headers, type_=None):
    got = client.get(f"{API}/notifications", headers=headers).json()
    return [n for n in got if type_ is None or n["type"] == type_]


def types(client, headers):
    return [n["type"] for n in notes(client, headers)]


def fixtures(client, users, tid):
    r = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 201, r.text
    return sorted(r.json(), key=lambda m: (m["round"], m["position"]))


def go(client, users, mid, path, **body):
    r = client.post(f"{API}/matches/{mid}/{path}", json=body or None, headers=users["org"])
    assert r.status_code in (200, 201), r.text
    return r.json()


def test_followers_hear_a_knockout_from_fixtures_to_champion(client, users):
    tid, team_ids = setup_with_teams(client, users, 2)
    follow(client, users["viewer"], tid)
    follow(client, users["cap1"], tid)  # a captain who also follows

    m = fixtures(client, users, tid)[0]
    assert types(client, users["viewer"]) == ["fixture_published"]
    assert notes(client, users["viewer"])[0]["message"] == "Fixtures for Spring Cup are published."

    r = client.patch(f"{API}/matches/{m['id']}", json={"scheduled_at": "2027-01-05T15:00+06:00"}, headers=users["org"])
    assert r.status_code == 200
    moved = notes(client, users["viewer"], "time_changed")[0]["message"]
    assert moved.startswith("Team 1 vs Team 2 (Spring Cup) is now scheduled for")

    go(client, users, m["id"], "start")
    live = notes(client, users["viewer"], "match_live")
    assert [(n["message"], n["link"]) for n in live] == [("Live now: Team 1 vs Team 2 (Spring Cup).", f"/matches/{m['id']}")]
    go(client, users, m["id"], "events", kind="goal", team_id=team_ids[0], client_id="g1")
    go(client, users, m["id"], "finish")
    go(client, users, m["id"], "start")  # reopened to fix an event: not "live" news again
    go(client, users, m["id"], "finish")
    assert len(notes(client, users["viewer"], "match_live")) == 1
    assert notes(client, users["viewer"], "match_finished") == []  # that one is for the teams

    go(client, users, m["id"], "confirm")
    assert types(client, users["viewer"])[:2] == ["champion", "result_available"]
    assert notes(client, users["viewer"], "champion")[0]["message"] == "Team 1 are the champions of Spring Cup!"
    assert notes(client, users["viewer"], "result_available")[0]["message"] == "Result available: Team 1 1–0 Team 2 (Spring Cup)."

    # The captain who follows got each event once, the other captain too.
    for who in ("cap1", "cap2"):
        got = types(client, users[who])
        for kind in ("fixture_published", "time_changed", "match_live", "result_available", "champion"):
            assert got.count(kind) == 1, (who, kind)


def test_a_corrected_final_crowns_a_new_champion(client, users):
    tid, team_ids = setup_with_teams(client, users, 2)
    follow(client, users["viewer"], tid)
    m = fixtures(client, users, tid)[0]
    go(client, users, m["id"], "result", home_score=2, away_score=1)
    go(client, users, m["id"], "result", home_score=2, away_score=1)  # same winner: no new champion notice
    assert len(notes(client, users["viewer"], "champion")) == 1
    go(client, users, m["id"], "result", home_score=0, away_score=1)
    champions = [n["message"] for n in notes(client, users["viewer"], "champion")]
    assert champions == ["After a corrected result, Team 2 are now the champions of Spring Cup!",
                         "Team 1 are the champions of Spring Cup!"]
    assert notes(client, users["viewer"], "result_available")[0]["message"].startswith("Result corrected:")


def test_every_captain_hears_the_champion(client, users):
    tid, team_ids = setup_with_teams(client, users, 4, fmt="league")
    for m in fixtures(client, users, tid):
        go(client, users, m["id"], "result", home_score=1, away_score=0)
    for i in range(1, 5):
        assert len(notes(client, users[f"cap{i}"], "champion")) == 1


def test_unfollowing_stops_the_notices(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    follow(client, users["viewer"], tid)
    follow(client, users["viewer"], tid, "delete")
    m = fixtures(client, users, tid)[0]
    go(client, users, m["id"], "result", home_score=1, away_score=0)
    assert notes(client, users["viewer"]) == []


def test_registration_approval_and_scorer_news_stay_private(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    follow(client, users["viewer"], t["id"])
    for i, name in ((1, "Alpha"), (2, "Beta")):
        team = client.post(f"{API}/tournaments/{t['id']}/teams", json={"name": name, "players": players(3)},
                           headers=users[f"cap{i}"]).json()
        client.post(f"{API}/teams/{team['id']}/review", json={"decision": "approved"}, headers=users["org"])
    assert notes(client, users["viewer"]) == []  # registrations and approvals aren't followers' news

    r = client.patch(f"{API}/tournaments/{t['id']}/status", json={"status": "registration_closed"},
                     headers=users["org"])
    assert r.status_code == 200
    m = fixtures(client, users, t["id"])[0]
    scorer = client.get(f"{API}/users?role=scorer", headers=users["org"]).json()[0]["id"]
    client.patch(f"{API}/matches/{m['id']}", json={"scorer_id": scorer}, headers=users["org"])
    assert types(client, users["viewer"]) == ["fixture_published"]


def test_followers_get_the_whole_knockout_draw_in_one_notice(client, users):
    tid, team_ids = setup_with_teams(client, users, 8, fmt="groups")
    follow(client, users["viewer"], tid)
    follow(client, users["cap1"], tid)
    fixtures(client, users, tid)
    play_groups(client, users, tid, team_ids)

    draws = notes(client, users["viewer"], "knockout_draw")
    assert len(draws) == 1
    message = draws[0]["message"]
    assert message.startswith("The knockout of Spring Cup is set. Semi-finals: ")
    assert message.count(" v ") == 2 and draws[0]["link"] == f"/tournaments/{tid}?tab=bracket"
    # The following captain keeps the message about their own team, and only that one.
    mine = notes(client, users["cap1"], "knockout_draw")
    assert len(mine) == 1 and mine[0]["message"].startswith("Team 1 went through as")
