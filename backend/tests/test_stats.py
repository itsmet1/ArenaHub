"""Sprint 4, step 7: top scorers and cards from live events."""
from test_live_scoring import event, live_setup, post, roster

API = "/api/v1"


def test_top_scorers_and_cards_follow_the_live_events(client, users):
    tid, matches = live_setup(client, users, 4)
    m = matches[0]
    home, away = m["home_team"]["id"], m["away_team"]["id"]
    p1, p2 = roster(home)[:2]
    post(client, users, m["id"], "start")
    for _ in range(2):
        event(client, users, m["id"], kind="goal", team_id=home, player_id=p1)
    event(client, users, m["id"], kind="goal", team_id=home, player_id=p2)
    event(client, users, m["id"], kind="goal", team_id=away)  # scorer unknown: not listed
    event(client, users, m["id"], kind="own_goal", team_id=away, player_id=roster(away)[0])  # not a goal for the player
    event(client, users, m["id"], kind="yellow", team_id=away)
    event(client, users, m["id"], kind="yellow", team_id=away)
    red = event(client, users, m["id"], kind="red", team_id=home).json()
    undone = event(client, users, m["id"], kind="goal", team_id=home, player_id=p2).json()
    post(client, users, m["id"], f"events/{undone['events'][-1]['id']}/undo")

    s = client.get(f"{API}/tournaments/{tid}/stats").json()
    assert s["score_unit"] == "goals" and s["matches_with_events"] == 1
    assert [(p["player_name"], p["value"], p["matches"]) for p in s["top_scorers"]] == [("Player 1", 2, 1), ("Player 2", 1, 1)]
    assert s["top_scorers"][0]["team_name"] == m["home_team"]["name"]
    assert [(c["team_id"], c["yellow"], c["red"]) for c in s["cards"]] == [(home, 0, 1), (away, 2, 0)]
    assert red["events"][-1]["kind"] == "red"


def test_basketball_counts_points_and_cricket_has_no_stats(client, users):
    tid, matches = live_setup(client, users, sport="basketball")
    m = matches[0]
    p = roster(m["home_team"]["id"])[0]
    post(client, users, m["id"], "start")
    event(client, users, m["id"], kind="point", team_id=m["home_team"]["id"], player_id=p, value=3)
    event(client, users, m["id"], kind="point", team_id=m["home_team"]["id"], player_id=p, value=2)
    s = client.get(f"{API}/tournaments/{tid}/stats").json()
    assert s["score_unit"] == "points" and s["top_scorers"][0]["value"] == 5 and s["cards"] == []

    tid, _ = live_setup(client, users, sport="cricket")
    s = client.get(f"{API}/tournaments/{tid}/stats").json()
    assert s == {"score_unit": None, "top_scorers": [], "cards": [], "matches_with_events": 0}


def test_draft_tournament_stats_are_private(client, users):
    from conftest import create_tournament
    t = create_tournament(client, users["org"])
    assert client.get(f"{API}/tournaments/{t['id']}/stats").status_code == 404
    assert client.get(f"{API}/tournaments/{t['id']}/stats", headers=users["org"]).status_code == 200
