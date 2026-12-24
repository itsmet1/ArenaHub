"""Live cricket scoring: one event per delivery, innings checks, undo, and confirming the result.

Most tests play 1-over matches (6 legal balls an innings) to keep them short.
"""
from test_live_realtime import linked_channel
from test_live_scoring import API, event, live_setup, post
from test_realtime import media  # noqa: F401  (a fixture)


def match(client, users, fmt="league", overs=1, n=2):
    tid, matches = live_setup(client, users, n=n, fmt=fmt, sport="cricket", overs_per_innings=overs)
    m = matches[0]
    assert post(client, users, m["id"], "start").status_code == 200
    return tid, m


def ball(client, users, m, side, kind="run", value=1, who="scorer"):
    return event(client, users, m["id"], who=who, kind=kind, team_id=m[f"{side}_team"]["id"], value=value)


def period(client, users, m, name):
    r = event(client, users, m["id"], kind="period", period=name)
    assert r.status_code == 201, r.text
    return r


def test_a_whole_match_ball_by_ball(client, users):
    tid, m = match(client, users)
    live = client.get(f"{API}/matches/{m['id']}").json()
    assert live["rules"]["key"] == "cricket" and live["rules"]["uses_clock"] is False
    assert live["overs_per_innings"] == 1

    # Home bats first: 4, dot, wide, 6, wicket, no-ball (+2 off the bat), 2 byes, 1 = 17/1 off 6 balls.
    for kind, value in [("run", 4), ("run", 0), ("wide", 1), ("run", 6), ("wicket", 1),
                        ("no_ball", 3), ("bye", 2), ("run", 1)]:
        r = ball(client, users, m, "home", kind, value)
        assert r.status_code == 201, r.text
    out = r.json()
    assert (out["home_score"], out["home_wickets"], out["home_balls"]) == (17, 1, 6)
    assert out["batted_first_team_id"] == m["home_team"]["id"]
    assert out["events"][-1]["minute"] == 6  # legal balls in the innings: 1.0 overs
    assert [e["minute"] for e in out["events"]] == [1, 2, 2, 3, 4, 4, 5, 6]

    r = ball(client, users, m, "home")
    assert r.status_code == 400 and "used all 1.0 overs" in r.json()["detail"]
    r = ball(client, users, m, "away")
    assert r.status_code == 400 and "isn't batting" in r.json()["detail"]
    period(client, users, m, "Innings break")
    assert ball(client, users, m, "away").status_code == 400
    period(client, users, m, "2nd innings")
    r = ball(client, users, m, "home")
    assert r.status_code == 400 and "batted in the 1st innings" in r.json()["detail"]

    for _ in range(3):
        assert ball(client, users, m, "away", value=6).status_code == 201
    r = ball(client, users, m, "away")
    assert r.status_code == 400 and "passed the target" in r.json()["detail"]

    assert post(client, users, m["id"], "finish").status_code == 200
    r = post(client, users, m["id"], "confirm", who="org")
    assert r.status_code == 200, r.text
    away = m["away_team"]["name"]
    assert r.json()["result_text"] == f"{away} won by 10 wickets (3 balls left)"
    rows = {x["team_name"]: x for x in client.get(f"{API}/tournaments/{tid}/standings").json()["table"]}
    # 18 in half an over = 36 an over; 17 in one over = 17 an over
    assert (rows[away]["points"], rows[away]["nrr"]) == (2, 19.0)
    assert rows[m["home_team"]["name"]]["nrr"] == -19.0


def test_undo_restores_wickets_balls_and_the_batting_order(client, users):
    _, m = match(client, users)
    first = ball(client, users, m, "away", "run", 2).json()["events"][-1]
    wicket = ball(client, users, m, "away", "wicket").json()["events"][-1]
    r = post(client, users, m["id"], f"events/{wicket['id']}/undo")
    assert (r.json()["away_score"], r.json()["away_wickets"], r.json()["away_balls"]) == (2, 0, 1)
    r = post(client, users, m["id"], f"events/{first['id']}/undo")
    assert r.json()["batted_first_team_id"] is None
    assert ball(client, users, m, "home").status_code == 201  # nobody has batted: home may open


def test_values_must_fit_the_delivery(client, users):
    _, m = match(client, users)
    assert ball(client, users, m, "home", "run", 0).status_code == 201  # a dot ball
    for kind, value in [("run", 7), ("wide", 0), ("no_ball", 8), ("bye", 0), ("goal", 1)]:
        assert ball(client, users, m, "home", kind, value).status_code == 400, (kind, value)


def test_ten_wickets_end_the_innings(client, users):
    _, m = match(client, users, overs=2)
    for _ in range(10):
        assert ball(client, users, m, "home", "wicket").status_code == 201
    r = ball(client, users, m, "home")
    assert r.status_code == 400 and "all out" in r.json()["detail"]


def test_rain_no_result_on_confirm(client, users):
    tid, m = match(client, users)
    ball(client, users, m, "home", "run", 4)
    post(client, users, m["id"], "finish")
    r = post(client, users, m["id"], "confirm", who="org", no_result=True)
    assert r.status_code == 200, r.text
    assert (r.json()["no_result"], r.json()["home_score"], r.json()["result_text"]) == (True, None, "No result")
    assert sorted(x["points"] for x in client.get(f"{API}/tournaments/{tid}/standings").json()["table"]) == [1, 1]


def test_no_result_is_for_cricket_leagues_only(client, users):
    _, m = match(client, users, fmt="knockout")
    post(client, users, m["id"], "finish")
    assert post(client, users, m["id"], "confirm", who="org", no_result=True).status_code == 400

    _, football = live_setup(client, users)
    post(client, users, football[0]["id"], "start")
    post(client, users, football[0]["id"], "finish")
    assert post(client, users, football[0]["id"], "confirm", who="org", no_result=True).status_code == 400


def test_a_tied_knockout_needs_the_super_over_winner(client, users):
    _, m = match(client, users, fmt="knockout")
    ball(client, users, m, "home", "run", 4)
    period(client, users, m, "2nd innings")
    ball(client, users, m, "away", "run", 4)
    post(client, users, m["id"], "finish")
    assert post(client, users, m["id"], "confirm", who="org").status_code == 400
    r = post(client, users, m["id"], "confirm", who="org", winner_team_id=m["home_team"]["id"])
    assert r.status_code == 200
    assert r.json()["result_text"] == f"Match tied · {m['home_team']['name']} won the super over"


def test_a_resent_ball_is_stored_once(client, users):
    _, m = match(client, users)
    body = {"kind": "run", "team_id": m["home_team"]["id"], "value": 4, "client_id": "phone-ball-1"}
    assert event(client, users, m["id"], **body).status_code == 201
    r = event(client, users, m["id"], **body)
    assert r.status_code == 200 and (r.json()["home_score"], r.json()["home_balls"]) == (4, 1)


# ---------- the live line and the stream overlay (step 5) ----------


def test_the_live_line_follows_the_match(client, users):
    _, m = match(client, users, overs=2)
    home, away = m["home_team"]["name"], m["away_team"]["name"]

    def line():
        return client.get(f"{API}/matches/{m['id']}").json()["live_text"]

    assert line() is None  # no ball yet
    ball(client, users, m, "home", "run", 4)
    ball(client, users, m, "home", "run", 1)
    assert line() == f"{home} 5/0 (0.2 ov) · RR 15.00"
    period(client, users, m, "Innings break")
    assert line() == f"Target 6 for {away}"
    period(client, users, m, "2nd innings")
    ball(client, users, m, "away", "run", 1)
    assert line() == f"{away} need 5 runs from 11 balls · RRR 2.73"
    ball(client, users, m, "away", "wide", 4)
    assert line() == f"{away} need 1 run from 11 balls · RRR 0.55"
    ball(client, users, m, "away", "run", 6)
    assert line() == f"{away} won by 10 wickets (10 balls left)"  # decided; waiting for confirmation
    post(client, users, m["id"], "finish")
    confirmed = post(client, users, m["id"], "confirm", who="org").json()
    assert (confirmed["live_text"], confirmed["result_text"]) == (None, f"{away} won by 10 wickets (10 balls left)")


def test_bowled_out_first_sets_the_target(client, users):
    _, m = match(client, users, overs=2)
    for _ in range(10):
        ball(client, users, m, "home", "wicket")
    assert client.get(f"{API}/matches/{m['id']}").json()["live_text"] == f"Target 1 for {m['away_team']['name']}"


def test_the_overlay_shows_wickets_overs_and_the_chase(client, users, media):
    _, m = match(client, users, overs=2)
    slug = linked_channel(client, users, m["id"])
    away = m["away_team"]["name"]

    def board():
        return client.get(f"{API}/channels/{slug}").json()["scoreboard"]

    ball(client, users, m, "home", "run", 6)
    ball(client, users, m, "home", "wicket")
    b = board()
    assert (b["source"], b["home_score"], b["home_wickets"], b["clock"]) == ("live", 6, 1, "0.2 ov")
    period(client, users, m, "2nd innings")
    ball(client, users, m, "away", "run", 2)
    b = board()
    assert (b["away_score"], b["away_wickets"], b["clock"]) == (2, 0, "0.1 ov")
    assert b["note"] == f"{away} need 5 runs from 11 balls · RRR 2.73"
    ball(client, users, m, "away", "run", 6)
    post(client, users, m["id"], "finish")
    post(client, users, m["id"], "confirm", who="org")
    b = board()
    assert (b["source"], b["clock"], b["note"]) == ("official", "Result", f"{away} won by 10 wickets (10 balls left)")


def test_football_overlay_has_no_cricket_fields(client, users, media):
    _, matches = live_setup(client, users)
    slug = linked_channel(client, users, matches[0]["id"])
    post(client, users, matches[0]["id"], "start")
    b = client.get(f"{API}/channels/{slug}").json()["scoreboard"]
    assert (b["home_wickets"], b["note"]) == (None, None)
