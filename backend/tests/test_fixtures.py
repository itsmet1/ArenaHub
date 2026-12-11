from itertools import combinations

from app.services.fixtures import round_robin_pairs, seeding_order
from conftest import setup_with_teams


# ---------- Pure functions ----------
def test_seeding_order_keeps_top_seeds_apart():
    assert seeding_order(2) == [1, 2]
    assert seeding_order(4) == [1, 4, 2, 3]
    assert seeding_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]


def test_round_robin_every_pair_once():
    for n in range(2, 10):
        ids = list(range(1, n + 1))
        days = round_robin_pairs(ids)
        games = [tuple(sorted(p)) for day in days for p in day]
        assert sorted(games) == sorted(combinations(ids, 2))
        for day in days:  # nobody plays twice on one matchday
            teams = [t for p in day for t in p]
            assert len(teams) == len(set(teams))


# ---------- Knockout through the API ----------
def test_knockout_8_teams(client, users):
    tid, teams = setup_with_teams(client, users, 8)
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 201
    matches = r.json()
    assert [m["round_name"] for m in matches].count("Quarter-finals") == 4
    assert [m["round_name"] for m in matches].count("Semi-finals") == 2
    assert [m["round_name"] for m in matches].count("Final") == 1
    assert client.get(f"/api/v1/tournaments/{tid}").json()["status"] == "in_progress"
    # Can't generate twice
    assert client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).status_code == 400


def test_knockout_byes_for_5_teams(client, users):
    tid, teams = setup_with_teams(client, users, 5)
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    first = [m for m in matches if m["round"] == 1]
    byes = [m for m in first if m["is_bye"]]
    assert len(first) == 4 and len(byes) == 3
    # Seeds 1, 2, 3 get byes and already appear in the semi-finals
    semis = [m for m in matches if m["round"] == 2]
    in_semis = {s[k]["id"] for s in semis for k in ("home_team", "away_team") if s[k]}
    assert in_semis == {teams[0], teams[1], teams[2]}


def test_knockout_needs_closed_registration_and_two_teams(client, users):
    tid, _ = setup_with_teams(client, users, 1)
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 400


def play(client, headers, match_id, h, a, winner=None):
    body = {"home_score": h, "away_score": a}
    if winner:
        body["winner_team_id"] = winner
    return client.post(f"/api/v1/matches/{match_id}/result", json=body, headers=headers)


def test_knockout_to_champion(client, users):
    tid, teams = setup_with_teams(client, users, 4)
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    sf1, sf2, final = matches
    # Final has no teams yet
    assert final["home_team"] is None and final["away_team"] is None
    assert play(client, users["org"], final["id"], 1, 0).status_code == 400

    assert play(client, users["org"], sf1["id"], 2, 1).status_code == 200
    # Draw in knockout needs a winner
    assert play(client, users["org"], sf2["id"], 1, 1).status_code == 400
    winner_sf2 = sf2["away_team"]["id"]
    assert play(client, users["org"], sf2["id"], 1, 1, winner_sf2).status_code == 200

    final = client.get(f"/api/v1/tournaments/{tid}/matches").json()[2]
    assert final["home_team"]["id"] == sf1["home_team"]["id"]
    assert final["away_team"]["id"] == winner_sf2

    # Correcting a semi-final result before the final is played moves the new winner
    assert play(client, users["org"], sf1["id"], 0, 3).status_code == 200
    final = client.get(f"/api/v1/tournaments/{tid}/matches").json()[2]
    assert final["home_team"]["id"] == sf1["away_team"]["id"]

    assert play(client, users["org"], final["id"], 2, 0).status_code == 200
    t = client.get(f"/api/v1/tournaments/{tid}").json()
    assert t["status"] == "completed"
    assert t["champion_team_id"] == sf1["away_team"]["id"]
    # Now the semi-final can't be changed any more
    assert play(client, users["org"], sf1["id"], 5, 0).status_code == 409


def test_only_assigned_scorer_enters_results(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    match = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]

    assert play(client, users["scorer"], match["id"], 1, 0).status_code == 403
    scorer_id = client.get("/api/v1/users?role=scorer", headers=users["org"]).json()[0]["id"]
    r = client.patch(f"/api/v1/matches/{match['id']}", json={"scorer_id": scorer_id}, headers=users["org"])
    assert r.status_code == 200
    assert play(client, users["scorer2"], match["id"], 1, 0).status_code == 403
    assert play(client, users["viewer"], match["id"], 1, 0).status_code == 403
    assert play(client, users["cap1"], match["id"], 1, 0).status_code == 403
    assert play(client, users["scorer"], match["id"], 1, 0).status_code == 200

    assigned = client.get("/api/v1/matches/assigned", headers=users["scorer"]).json()
    assert len(assigned) == 1 and assigned[0]["tournament_name"] == "Spring Cup"


def test_scorer_assignment_must_be_scorer(client, users):
    tid, _ = setup_with_teams(client, users, 2)
    match = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    viewer_id = client.get("/api/v1/auth/me", headers=users["viewer"]).json()["id"]
    r = client.patch(f"/api/v1/matches/{match['id']}", json={"scorer_id": viewer_id}, headers=users["org"])
    assert r.status_code == 400


def test_reset_fixtures(client, users):
    tid, _ = setup_with_teams(client, users, 4)
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    assert client.delete(f"/api/v1/tournaments/{tid}/fixtures", headers=users["org"]).status_code == 204
    assert client.get(f"/api/v1/tournaments/{tid}/matches").json() == []
    assert client.get(f"/api/v1/tournaments/{tid}").json()["status"] == "registration_closed"
    # Once a real result exists, reset is blocked
    matches = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    play(client, users["org"], matches[0]["id"], 1, 0)
    assert client.delete(f"/api/v1/tournaments/{tid}/fixtures", headers=users["org"]).status_code == 400
