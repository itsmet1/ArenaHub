"""Groups format, step 3: group tables, filling the knockout, and knockout rules only for knockout matches."""
from conftest import setup_with_teams

API = "/api/v1"


def fixtures(client, users, tid):
    r = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 201, r.text
    return r.json()


def matches_of(client, tid):
    return {m["id"]: m for m in client.get(f"{API}/tournaments/{tid}/matches").json()}


def result(client, users, mid, home, away, **extra):
    return client.post(f"{API}/matches/{mid}/result", json={"home_score": home, "away_score": away, **extra},
                       headers=users["org"])


def lower_wins(team_ids, m):
    """1-0 to the team registered first, so every group table follows registration order."""
    home, away = m["home_team"]["id"], m["away_team"]["id"]
    return (1, 0) if team_ids.index(home) < team_ids.index(away) else (0, 1)


def semis(client, tid):
    return sorted((m for m in matches_of(client, tid).values() if m["round_name"] == "Semi-finals"),
                  key=lambda m: m["position"])


def names(m):
    return (m["home_team"] and m["home_team"]["name"], m["away_team"] and m["away_team"]["name"])


def messages(client, users, who):
    return [n["message"] for n in client.get(f"{API}/notifications", headers=users[who]).json()]


def play_groups(client, users, tid, team_ids, live_last=False):
    group_stage = sorted((m for m in matches_of(client, tid).values() if m["group_label"]),
                         key=lambda m: (m["round"], m["position"]))
    for m in group_stage[:-1]:
        assert result(client, users, m["id"], *lower_wins(team_ids, m)).status_code == 200
        assert all(s["home_team"] is None for s in semis(client, tid))  # not until every group match is done
    last = group_stage[-1]
    if not live_last:
        assert result(client, users, last["id"], *lower_wins(team_ids, last)).status_code == 200
        return
    # The last group match is scored live and confirmed: that path fills the knockout too.
    home, away = lower_wins(team_ids, last)
    winner = last["home_team"]["id"] if home else last["away_team"]["id"]
    assert client.post(f"{API}/matches/{last['id']}/start", headers=users["org"]).status_code == 200
    r = client.post(f"{API}/matches/{last['id']}/events", json={"kind": "goal", "team_id": winner, "client_id": "g1"},
                    headers=users["org"])
    assert r.status_code == 201, r.text
    assert client.post(f"{API}/matches/{last['id']}/finish", headers=users["org"]).status_code == 200
    assert client.post(f"{API}/matches/{last['id']}/confirm", headers=users["org"]).status_code == 200


def test_groups_fill_the_knockout_and_crown_a_champion(client, users):
    tid, team_ids = setup_with_teams(client, users, 8, fmt="groups")  # A: 1 4 5 8, B: 2 3 6 7
    fixtures(client, users, tid)
    play_groups(client, users, tid, team_ids, live_last=True)

    table = client.get(f"{API}/tournaments/{tid}/standings").json()
    assert table["table"] == [] and [g["label"] for g in table["groups"]] == ["A", "B"]
    a, b = table["groups"]
    assert [r["team_name"] for r in a["table"]] == ["Team 1", "Team 4", "Team 5", "Team 8"]
    assert [r["points"] for r in a["table"]] == [9, 6, 3, 0]
    assert [r["team_name"] for r in b["table"]] == ["Team 2", "Team 3", "Team 6", "Team 7"]
    assert a["advance"] == 2 and a["complete"] and b["complete"]
    assert (table["matches_played"], table["matches_total"]) == (12, 12)  # group matches only

    # A1 v B2 and B1 v A2.
    s1, s2 = semis(client, tid)
    assert names(s1) == ("Team 1", "Team 3") and names(s2) == ("Team 2", "Team 4")
    assert any("Team 1 went through as Group A winner and play Team 3 in the Semi-finals" in x
               for x in messages(client, users, "cap1"))
    assert any("Team 5 finished 3rd in Group A and are out" in x for x in messages(client, users, "cap5"))

    # Knockout matches need a winner; the final crowns the champion.
    assert result(client, users, s1["id"], 1, 1).status_code == 400
    assert result(client, users, s1["id"], 1, 1, winner_team_id=s1["away_team"]["id"]).status_code == 200
    assert result(client, users, s2["id"], 2, 0).status_code == 200
    final = next(m for m in matches_of(client, tid).values() if m["round_name"] == "Final")
    assert names(final) == ("Team 3", "Team 2")
    assert result(client, users, final["id"], 0, 3).status_code == 200
    t = client.get(f"{API}/tournaments/{tid}").json()
    assert t["status"] == "completed" and t["champion_team_id"] == team_ids[1]


def test_group_matches_can_be_drawn(client, users):
    tid, _ = setup_with_teams(client, users, 6, fmt="groups")
    m = next(m for m in fixtures(client, users, tid) if m["group_label"])
    r = result(client, users, m["id"], 2, 2)
    assert r.status_code == 200 and r.json()["winner_team_id"] is None
    group = client.get(f"{API}/tournaments/{tid}/standings").json()["groups"][0]
    assert sorted(r["drawn"] for r in group["table"]) == [0, 1, 1]


def test_a_corrected_group_result_redraws_until_the_knockout_starts(client, users):
    tid, team_ids = setup_with_teams(client, users, 8, fmt="groups")
    fixtures(client, users, tid)
    play_groups(client, users, tid, team_ids)
    assert names(semis(client, tid)[0]) == ("Team 1", "Team 3")

    # Team 4 now beats Team 1: Team 4 tops Group A, Team 1 is runner-up.
    m = next(m for m in matches_of(client, tid).values()
             if {m["home_team"] and m["home_team"]["id"], m["away_team"] and m["away_team"]["id"]} == {team_ids[0], team_ids[3]})
    home_is_1 = m["home_team"]["id"] == team_ids[0]
    assert result(client, users, m["id"], *((0, 5) if home_is_1 else (5, 0))).status_code == 200
    s1, s2 = semis(client, tid)
    assert names(s1) == ("Team 4", "Team 3") and names(s2) == ("Team 2", "Team 1")
    assert any(x.startswith("After a corrected group result: Team 4 went through as Group A winner")
               for x in messages(client, users, "cap4"))

    # Once a knockout match starts, group results are fixed.
    assert client.post(f"{API}/matches/{s1['id']}/start", headers=users["org"]).status_code == 200
    r = result(client, users, m["id"], 1, 1)
    assert r.status_code == 409 and "knockout has started" in r.json()["detail"]


def test_match_knockout_flag(client, users):
    tid, _ = setup_with_teams(client, users, 6, fmt="groups")
    flags = {(m["group_label"] is None): m["knockout"] for m in fixtures(client, users, tid)}
    assert flags == {False: False, True: True}
    league, _ = setup_with_teams(client, users, 2, fmt="league", name="Other League")
    assert all(not m["knockout"] for m in fixtures(client, users, league))


def test_standings_for_each_format(client, users):
    ko, _ = setup_with_teams(client, users, 4, fmt="knockout")
    assert client.get(f"{API}/tournaments/{ko}/standings").status_code == 400
    league, _ = setup_with_teams(client, users, 3, fmt="league", name="Plain League")
    body = client.get(f"{API}/tournaments/{league}/standings").json()
    assert len(body["table"]) == 3 and body["groups"] == []


def cricket_card(m, winner_home=True):
    home, away = (150, 120) if winner_home else (120, 150)
    return {"home_score": home, "home_wickets": 5, "home_overs": "20",
            "away_score": away, "away_wickets": 10 if winner_home else 6, "away_overs": "18" if winner_home else "20",
            "batted_first_team_id": m["home_team"]["id"]}


def test_cricket_groups(client, users):
    tid, team_ids = setup_with_teams(client, users, 6, fmt="groups", sport="cricket")
    matches = fixtures(client, users, tid)
    group_stage = [m for m in matches if m["group_label"]]
    first, rest = group_stage[0], group_stage[1:]
    # No result is fine in a group.
    r = client.post(f"{API}/matches/{first['id']}/result", json={"no_result": True}, headers=users["org"])
    assert r.status_code == 200 and r.json()["no_result"]
    for m in rest:
        home_wins = team_ids.index(m["home_team"]["id"]) < team_ids.index(m["away_team"]["id"])
        if not home_wins:  # the away side chased: 150/6 in 20 beats 120/5
            body = cricket_card(m, winner_home=False)
            body.update(away_wickets=6, away_overs="19", home_wickets=10, home_overs="20")
            body["home_score"], body["away_score"] = 120, 121
        else:
            body = cricket_card(m)
        r = client.post(f"{API}/matches/{m['id']}/result", json=body, headers=users["org"])
        assert r.status_code == 200, r.text
    standings = client.get(f"{API}/tournaments/{tid}/standings").json()
    assert standings["cricket"] and len(standings["groups"]) == 2
    assert all(row["nrr"] is not None for g in standings["groups"] for row in g["table"])
    s1 = semis(client, tid)[0]
    assert s1["home_team"] and s1["away_team"] and s1["knockout"]
    # ...but not in the knockout.
    r = client.post(f"{API}/matches/{s1['id']}/result", json={"no_result": True}, headers=users["org"])
    assert r.status_code == 400
