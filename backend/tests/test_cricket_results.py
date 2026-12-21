"""Entering cricket results: the scorecard checks, the result text and what the result moves."""
from conftest import TestSession, setup_with_teams

from app.models import Notification


def cricket(client, users, n=3, fmt="league", **extra):
    tid, teams = setup_with_teams(client, users, n, fmt=fmt, sport="cricket", **extra)
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 201, r.text
    matches = [m for m in r.json() if not m["is_bye"] and m["home_team"] and m["away_team"]]
    return tid, teams, matches


def card(m, first, home, away, **extra):
    """`home`/`away` are (runs, wickets, overs); `first` is "home" or "away"."""
    body = {
        "home_score": home[0], "home_wickets": home[1], "home_overs": home[2],
        "away_score": away[0], "away_wickets": away[1], "away_overs": away[2],
        "batted_first_team_id": m[f"{first}_team"]["id"],
    }
    body.update(extra)
    return body


def post(client, users, m, body, who="org"):
    return client.post(f"/api/v1/matches/{m['id']}/result", json=body, headers=users[who])


def test_a_win_batting_first_is_by_runs(client, users):
    tid, _, (m, *_) = cricket(client, users)
    r = post(client, users, m, card(m, "home", (180, 6, "20"), (150, 10, "17.2")))
    assert r.status_code == 200, r.text
    out = r.json()
    home = m["home_team"]["name"]
    assert (out["home_score"], out["home_wickets"], out["home_balls"]) == (180, 6, 120)
    assert (out["away_score"], out["away_wickets"], out["away_balls"]) == (150, 10, 104)
    assert out["winner_team_id"] == m["home_team"]["id"]
    assert out["result_text"] == f"{home} won by 30 runs"
    assert out["overs_per_innings"] == 20
    row = next(x for x in client.get(f"/api/v1/tournaments/{tid}/standings").json()["table"] if x["team_name"] == home)
    assert (row["points"], row["nrr"]) == (2, 1.5)  # 180/20 - 150/20: bowled out counts all 20 overs


def test_a_chase_is_won_by_wickets_with_balls_left(client, users):
    _, _, (m, *_) = cricket(client, users)
    r = post(client, users, m, card(m, "home", (150, 8, "20"), (151, 4, "17")))
    away = m["away_team"]["name"]
    assert r.json()["result_text"] == f"{away} won by 6 wickets (18 balls left)"

    r = post(client, users, m, card(m, "home", (150, 8, "20"), (152, 9, "19.5")))
    assert r.json()["result_text"] == f"{away} won by 1 wicket (1 ball left)"

    r = post(client, users, m, card(m, "home", (150, 8, "20"), (154, 3, "20")))
    assert r.json()["result_text"] == f"{away} won by 7 wickets"


def test_one_run(client, users):
    _, _, (m, *_) = cricket(client, users)
    r = post(client, users, m, card(m, "away", (139, 7, "20"), (140, 5, "20")))
    assert r.json()["result_text"] == f"{m['away_team']['name']} won by 1 run"


def test_impossible_scorecards_are_refused(client, users):
    _, _, (m, *_) = cricket(client, users, overs_per_innings=10)
    cases = {
        "missing overs": {**card(m, "home", (90, 3, "10"), (60, 10, "8")), "away_overs": None},
        "missing batting order": {**card(m, "home", (90, 3, "10"), (60, 10, "8")), "batted_first_team_id": None},
        "too many overs": card(m, "home", (90, 3, "10.1"), (60, 10, "8")),
        "seven balls": card(m, "home", (90, 3, "9.6"), (60, 10, "8")),
        "not a team here": {**card(m, "home", (90, 3, "10"), (60, 10, "8")), "batted_first_team_id": 999},
        "chased and all out": card(m, "home", (90, 3, "10"), (91, 10, "9.4")),
    }
    for name, body in cases.items():
        r = post(client, users, m, body)
        assert r.status_code == 400, f"{name}: {r.status_code} {r.text}"
    r = post(client, users, m, {**card(m, "home", (90, 3, "10"), (60, 10, "8")), "home_wickets": 11})
    assert r.status_code == 422
    r = post(client, users, m, {"home_score": 90, "away_score": 60})
    assert r.status_code == 400 and "wickets" in r.json()["detail"]


def test_no_result_gives_tie_points_and_can_be_corrected(client, users):
    tid, _, (m, *_) = cricket(client, users)
    r = post(client, users, m, {"no_result": True})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["status"], out["no_result"], out["home_score"], out["winner_team_id"]) == ("completed", True, None, None)
    assert out["result_text"] == "No result"
    table = client.get(f"/api/v1/tournaments/{tid}/standings").json()["table"]
    assert sorted(x["points"] for x in table) == [0, 1, 1]

    r = post(client, users, m, card(m, "home", (120, 2, "15"), (119, 9, "20")))
    assert r.status_code == 200
    assert r.json()["no_result"] is False
    assert sorted(x["points"] for x in client.get(f"/api/v1/tournaments/{tid}/standings").json()["table"]) == [0, 0, 2]


def test_the_last_match_abandoned_still_finishes_the_league(client, users):
    tid, _, matches = cricket(client, users)
    for m in matches[:-1]:
        assert post(client, users, m, card(m, "home", (120, 2, "15"), (119, 9, "20"))).status_code == 200
    assert post(client, users, matches[-1], {"no_result": True}).status_code == 200
    t = client.get(f"/api/v1/tournaments/{tid}", headers=users["org"]).json()
    assert t["status"] == "completed" and t["champion_team_id"] is not None


def test_knockout_ties_go_to_a_super_over_and_need_a_result(client, users):
    _, _, matches = cricket(client, users, n=4, fmt="knockout")
    m = matches[0]
    assert post(client, users, m, {"no_result": True}).status_code == 400
    tie = card(m, "home", (150, 8, "20"), (150, 6, "20"))
    assert post(client, users, m, tie).status_code == 400  # level: who won the super over?
    r = post(client, users, m, {**tie, "winner_team_id": m["away_team"]["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["result_text"] == f"Match tied · {m['away_team']['name']} won the super over"
    final = client.get(f"/api/v1/matches/{r.json()['next_match_id']}").json()
    assert m["away_team"]["id"] in (final["home_team"] and final["home_team"]["id"],
                                    final["away_team"] and final["away_team"]["id"])


def test_a_league_tie_is_a_tie(client, users):
    _, _, (m, *_) = cricket(client, users)
    r = post(client, users, m, card(m, "home", (150, 8, "20"), (150, 6, "20")))
    assert (r.json()["winner_team_id"], r.json()["result_text"]) == (None, "Match tied")


def test_captains_are_told_the_result_in_words(client, users):
    _, _, (m, *_) = cricket(client, users)
    post(client, users, m, card(m, "home", (180, 6, "20"), (150, 10, "17.2")))
    db = TestSession()
    messages = [n.message for n in db.query(Notification).filter_by(type="result_available")]
    db.close()
    assert messages and all(f"{m['home_team']['name']} won by 30 runs" in msg for msg in messages)


def test_the_assigned_scorer_can_enter_it_too(client, users):
    _, _, (m, *_) = cricket(client, users)
    scorer_id = client.get("/api/v1/auth/me", headers=users["scorer"]).json()["id"]
    assert client.patch(f"/api/v1/matches/{m['id']}", json={"scorer_id": scorer_id},
                        headers=users["org"]).status_code == 200
    r = post(client, users, m, card(m, "home", (180, 6, "20"), (150, 10, "17.2")), who="scorer")
    assert r.status_code == 200, r.text


def test_other_sports_are_unchanged(client, users):
    tid, _ = setup_with_teams(client, users, 2, fmt="league")
    m = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()[0]
    assert post(client, users, m, {"no_result": True}).status_code == 400
    assert post(client, users, m, {"home_score": 2}).status_code == 422
    r = post(client, users, m, {"home_score": 2, "away_score": 1})
    assert r.status_code == 200
    assert (r.json()["overs_per_innings"], r.json()["result_text"]) == (None, None)
