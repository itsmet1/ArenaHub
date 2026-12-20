import pytest
from sqlalchemy import select

from app.models import Notification, User
from conftest import (
    TestSession,
    create_tournament,
    open_registration,
    players,
    setup_with_teams,
)


def play(client, headers, match_id, h, a):
    r = client.post(f"/api/v1/matches/{match_id}/result", json={"home_score": h, "away_score": a},
                    headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_league_fixtures_and_standings(client, users):
    tid, teams = setup_with_teams(client, users, 4, fmt="league")
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    assert len(matches) == 6  # 4 teams -> 6 games
    assert {m["round_name"] for m in matches} == {"Matchday 1", "Matchday 2", "Matchday 3"}

    s = client.get(f"/api/v1/tournaments/{tid}/standings").json()
    assert s["matches_played"] == 0 and s["matches_total"] == 6 and s["most_wins"] is None

    m1 = play(client, users["org"], matches[0]["id"], 3, 1)
    m2 = play(client, users["org"], matches[1]["id"], 2, 2)
    s = client.get(f"/api/v1/tournaments/{tid}/standings").json()
    table = {row["team_name"]: row for row in s["table"]}
    winner = m1["home_team"]["name"]
    assert table[winner]["points"] == 3 and table[winner]["goal_difference"] == 2
    assert table[m1["away_team"]["name"]]["lost"] == 1
    assert table[m2["home_team"]["name"]]["drawn"] == 1 and table[m2["home_team"]["name"]]["points"] == 1
    assert s["table"][0]["team_name"] == winner
    assert s["best_attack"]["value"] == 3

    # Correcting a league result recalculates the table
    play(client, users["org"], matches[0]["id"], 0, 0)
    s = client.get(f"/api/v1/tournaments/{tid}/standings").json()
    assert {r["team_name"]: r for r in s["table"]}[winner]["points"] == 1

    for m in matches[1:]:
        play(client, users["org"], m["id"], 1, 0)
    t = client.get(f"/api/v1/tournaments/{tid}").json()
    assert t["status"] == "completed"
    assert t["champion_team_id"] == client.get(f"/api/v1/tournaments/{tid}/standings").json()["table"][0]["team_id"]


def test_odd_league_and_double_round_robin(client, users):
    tid, _ = setup_with_teams(client, users, 5, fmt="league")
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={"double_round_robin": True},
                          headers=users["org"]).json()
    assert len(matches) == 20  # 5 teams: 10 pairs, played twice


def test_standings_not_for_knockout(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    assert client.get(f"/api/v1/tournaments/{tid}/standings").status_code == 400


def notes(client, headers):
    return client.get("/api/v1/notifications", headers=headers).json()


def test_notification_limit_accepts_minimum_and_maximum(client, users):
    with TestSession() as db:
        user = db.scalar(select(User).where(User.username == "cap1"))
        db.add_all(
            [
                Notification(
                    user_id=user.id,
                    type=f"limit_test_{index}",
                    message="Limit validation test",
                )
                for index in range(105)
            ]
        )
        db.commit()

    minimum = client.get("/api/v1/notifications?limit=1", headers=users["cap1"])
    maximum = client.get("/api/v1/notifications?limit=100", headers=users["cap1"])
    default = client.get("/api/v1/notifications", headers=users["cap1"])

    assert minimum.status_code == 200 and len(minimum.json()) == 1
    assert maximum.status_code == 200 and len(maximum.json()) == 100
    assert default.status_code == 200 and len(default.json()) == 50


@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_notification_limit_rejects_out_of_range_values(client, users, limit):
    response = client.get(
        f"/api/v1/notifications?limit={limit}",
        headers=users["cap1"],
    )

    assert response.status_code == 422


def test_notifications_flow(client, users):
    t = create_tournament(client, users["org"], fmt="league")
    open_registration(client, users["org"], t["id"])
    team = client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Alpha", "players": players(3)},
                       headers=users["cap1"]).json()
    client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Beta", "players": players(3)},
                headers=users["cap2"])

    # Organizer is told about new registrations
    assert [n["type"] for n in notes(client, users["org"])] == ["team_registered", "team_registered"]

    # Captain told about approval
    client.post(f"/api/v1/teams/{team['id']}/review", json={"decision": "approved"}, headers=users["org"])
    beta = [x for x in client.get(f"/api/v1/tournaments/{t['id']}/teams", headers=users["org"]).json()
            if x["name"] == "Beta"][0]
    client.post(f"/api/v1/teams/{beta['id']}/review", json={"decision": "approved"}, headers=users["org"])
    assert notes(client, users["cap1"])[0]["type"] == "team_approved"

    # Fixtures published
    client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_closed"},
                 headers=users["org"])
    match = client.post(f"/api/v1/tournaments/{t['id']}/fixtures", json={}, headers=users["org"]).json()[0]
    assert notes(client, users["cap2"])[0]["type"] == "fixture_published"

    # Time changed + scorer assigned
    scorer_id = client.get("/api/v1/users?role=scorer", headers=users["org"]).json()[0]["id"]
    client.patch(f"/api/v1/matches/{match['id']}", json={"scheduled_at": "2027-01-05 15:00", "scorer_id": scorer_id},
                 headers=users["org"])
    assert notes(client, users["cap1"])[0]["type"] == "time_changed"
    assert notes(client, users["scorer"])[0]["type"] == "scorer_assigned"

    # Result available
    play(client, users["scorer"], match["id"], 2, 1)
    assert notes(client, users["cap1"])[0]["type"] == "result_available"
    assert "2–1" in notes(client, users["cap1"])[0]["message"]

    # Unread count & mark read
    count = client.get("/api/v1/notifications/unread-count", headers=users["cap1"]).json()["count"]
    assert count == 4
    first = notes(client, users["cap1"])[0]
    client.post(f"/api/v1/notifications/{first['id']}/read", headers=users["cap1"])
    assert client.get("/api/v1/notifications/unread-count", headers=users["cap1"]).json()["count"] == 3
    # Can't mark someone else's
    assert client.post(f"/api/v1/notifications/{first['id']}/read", headers=users["cap2"]).status_code == 404
    client.post("/api/v1/notifications/read-all", headers=users["cap1"])
    assert client.get("/api/v1/notifications/unread-count", headers=users["cap1"]).json()["count"] == 0
