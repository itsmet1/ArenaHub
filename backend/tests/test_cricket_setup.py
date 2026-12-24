"""Cricket tournaments: overs per innings, cricket points defaults and the new match fields."""
from conftest import TestSession, create_tournament, setup_with_teams

from app.models import Match, MatchStatus


def test_cricket_gets_overs_and_cricket_points(client, users):
    t = create_tournament(client, users["org"], sport="Cricket")
    assert t["overs_per_innings"] == 20
    assert (t["points_win"], t["points_draw"], t["points_loss"]) == (2, 1, 0)


def test_cricket_keeps_the_organizers_own_settings(client, users):
    t = create_tournament(client, users["org"], sport="cricket", overs_per_innings=10,
                          points_win=4, points_draw=2, points_loss=0)
    assert t["overs_per_innings"] == 10
    assert (t["points_win"], t["points_draw"], t["points_loss"]) == (4, 2, 0)


def test_other_sports_have_no_overs(client, users):
    t = create_tournament(client, users["org"], sport="football", overs_per_innings=20)
    assert t["overs_per_innings"] is None
    assert (t["points_win"], t["points_draw"]) == (3, 1)


def test_overs_must_be_sensible(client, users):
    for bad in (0, 51):
        r = client.post("/api/v1/tournaments", headers=users["org"], json={
            "name": "Bad Cup", "sport": "cricket", "format": "league", "overs_per_innings": bad})
        assert r.status_code == 422


def test_overs_change_until_a_match_is_played(client, users):
    tid, _ = setup_with_teams(client, users, 3, fmt="league", sport="cricket")
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"overs_per_innings": 10}, headers=users["org"])
    assert r.status_code == 200 and r.json()["overs_per_innings"] == 10
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"overs_per_innings": None}, headers=users["org"])
    assert r.status_code == 422

    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code in (200, 201), r.text
    matches = client.get(f"/api/v1/tournaments/{tid}/matches").json()
    m = next(x for x in matches if not x["is_bye"])
    for key in ("home_wickets", "away_wickets", "home_balls", "away_balls", "batted_first_team_id"):
        assert m[key] is None
    assert m["no_result"] is False
    # Still allowed: nothing has been played.
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"overs_per_innings": 12}, headers=users["org"])
    assert r.status_code == 200

    db = TestSession()
    db.get(Match, m["id"]).status = MatchStatus.completed
    db.commit()
    db.close()
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"overs_per_innings": 20}, headers=users["org"])
    assert r.status_code == 400


def test_overs_only_for_cricket(client, users):
    t = create_tournament(client, users["org"])
    r = client.patch(f"/api/v1/tournaments/{t['id']}", json={"overs_per_innings": 20}, headers=users["org"])
    assert r.status_code == 400
