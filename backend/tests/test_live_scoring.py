"""Sprint 4, step 2: sport rules and the live-scoring endpoints."""
from datetime import timedelta

import pytest
from conftest import TestSession, setup_with_teams

from app.models import Match, MatchEvent, Team, User
from app.services import scoring

API = "/api/v1"


def user_id(email: str) -> int:
    db = TestSession()
    uid = db.query(User).filter_by(email=email).one().id
    db.close()
    return uid


def roster(team_id: int) -> list[int]:
    db = TestSession()
    ids = [p.id for p in db.get(Team, team_id).players]
    db.close()
    return ids


def live_setup(client, users, n=2, fmt="knockout", **extra):
    """Fixtures for n teams; the first match gets scorer@t.dev. Returns (tournament id, matches)."""
    tid, _ = setup_with_teams(client, users, n, fmt=fmt, **extra)
    matches = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    m = matches[0]
    r = client.patch(f"{API}/matches/{m['id']}", json={"scorer_id": user_id("scorer@t.dev")}, headers=users["org"])
    assert r.status_code == 200, r.text
    return tid, matches


def post(client, users, match_id, path, who="scorer", **body):
    return client.post(f"{API}/matches/{match_id}/{path}", json=body or None, headers=users[who])


def event(client, users, match_id, who="scorer", **body):
    return client.post(f"{API}/matches/{match_id}/events", json=body, headers=users[who])


def test_full_football_match_from_kick_off_to_confirmed_result(client, users):
    tid, matches = live_setup(client, users, 4)
    m = matches[0]
    mid, home, away = m["id"], m["home_team"]["id"], m["away_team"]["id"]

    r = post(client, users, mid, "start")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "live" and (r.json()["home_score"], r.json()["away_score"]) == (0, 0)
    assert r.json()["rules"]["key"] == "football" and r.json()["can_score"] and not r.json()["can_confirm"]

    scorer_player = roster(home)[0]
    assert event(client, users, mid, kind="period", period="1st half").status_code == 201
    r = event(client, users, mid, kind="goal", team_id=home, player_id=scorer_player, minute=12)
    assert r.status_code == 201
    assert event(client, users, mid, kind="yellow", team_id=away, minute=30).status_code == 201
    # an own goal by the away side counts for home
    r = event(client, users, mid, kind="own_goal", team_id=away, minute=55)
    body = r.json()
    assert (body["home_score"], body["away_score"]) == (2, 0)
    assert body["period"] == "1st half"
    goal = next(e for e in body["events"] if e["kind"] == "goal")
    assert goal["player_name"] == "Player 1" and goal["seq"] == 2 and goal["minute"] == 12

    # undo the own goal
    own_goal = body["events"][-1]
    r = post(client, users, mid, f"events/{own_goal['id']}/undo")
    assert (r.json()["home_score"], r.json()["away_score"]) == (1, 0)
    assert r.json()["events"][-1]["voided"] is True

    r = post(client, users, mid, "finish")
    assert r.json()["status"] == "finished"
    assert post(client, users, mid, "confirm").status_code == 403  # the scorer can't confirm

    notes_before = len(client.get(f"{API}/notifications", headers=users["cap1"]).json())
    r = post(client, users, mid, "confirm", who="org")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed" and r.json()["winner_team_id"] == home
    # the winner moved into the next round, and the captains were told
    final = next(x for x in client.get(f"{API}/tournaments/{tid}/matches").json() if x["id"] == m["next_match_id"])
    assert home in (final["home_team"] and final["home_team"]["id"], final["away_team"] and final["away_team"]["id"])
    notes = client.get(f"{API}/notifications", headers=users["cap1"]).json()
    assert len(notes) == notes_before + 1 and notes[0]["type"] == "result_available"

    # the public can follow it; the confirmed match can't be scored again
    public = client.get(f"{API}/matches/{mid}")
    assert public.status_code == 200 and public.json()["can_score"] is False
    assert len(public.json()["events"]) == 4
    assert post(client, users, mid, "start", who="org").status_code == 409


def test_only_the_assigned_scorer_or_the_organizer_can_score(client, users):
    _, matches = live_setup(client, users)
    mid = matches[0]["id"]
    assert client.post(f"{API}/matches/{mid}/start").status_code == 401
    for who in ("scorer2", "viewer", "cap1", "org2"):
        assert post(client, users, mid, "start", who=who).status_code == 403, who
    assert post(client, users, mid, "start", who="org").status_code == 200
    assert event(client, users, mid, who="admin", kind="period", period="1st half").status_code == 201


def test_events_only_while_live(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    home = m["home_team"]["id"]
    assert event(client, users, m["id"], kind="goal", team_id=home).status_code == 409
    post(client, users, m["id"], "start")
    post(client, users, m["id"], "finish")
    assert event(client, users, m["id"], kind="goal", team_id=home).status_code == 409
    # reopening a finished match lets the scorer fix it
    assert post(client, users, m["id"], "start").json()["status"] == "live"
    assert event(client, users, m["id"], kind="goal", team_id=home).status_code == 201


@pytest.mark.parametrize("body, message", [
    ({"kind": "touchdown", "team_id": "HOME"}, "isn't an event"),
    ({"kind": "goal"}, "Choose the team"),
    ({"kind": "period", "period": "3rd half"}, "Periods in football"),
    ({"kind": "period"}, "period's name"),
    ({"kind": "goal", "team_id": "OTHER"}, "isn't playing"),
    ({"kind": "goal", "team_id": "HOME", "player_id": "AWAY_PLAYER"}, "isn't in the chosen team"),
    ({"kind": "goal", "team_id": "HOME", "value": 2}, "worth 1"),
])
def test_events_are_checked_against_the_sport_rules(client, users, body, message):
    _, matches = live_setup(client, users, 4)
    m, other = matches[0], matches[1]
    sub = {"HOME": m["home_team"]["id"], "OTHER": other["home_team"]["id"],
           "AWAY_PLAYER": roster(m["away_team"]["id"])[0]}
    body = {k: sub.get(v, v) for k, v in body.items()}
    post(client, users, m["id"], "start")
    r = event(client, users, m["id"], **body)
    assert r.status_code == 400 and message in r.json()["detail"], r.text


def test_a_resent_event_is_stored_once(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    body = {"kind": "goal", "team_id": m["home_team"]["id"], "client_id": "phone-7f3a"}
    first, again = event(client, users, m["id"], **body), event(client, users, m["id"], **body)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["home_score"] == 1 and len(again.json()["events"]) == 1


def test_stale_version_is_refused(client, users):
    _, matches = live_setup(client, users)
    mid = matches[0]["id"]
    r = post(client, users, mid, "start")
    version = r.json()["version"]
    assert r.headers["ETag"] == f'"{version}"'
    goal = event(client, users, mid, kind="goal", team_id=matches[0]["home_team"]["id"]).json()
    # another tab still thinks the match is at the old version
    stale = client.post(f"{API}/matches/{mid}/events/{goal['events'][0]['id']}/undo",
                        headers={**users["scorer"], "If-Match": f'"{version}"'})
    assert stale.status_code == 409 and "another device" in stale.json()["detail"]
    fresh = client.post(f"{API}/matches/{mid}/events/{goal['events'][0]['id']}/undo",
                        headers={**users["scorer"], "If-Match": str(goal["version"])})
    assert fresh.status_code == 200 and fresh.json()["home_score"] == 0
    assert client.post(f"{API}/matches/{mid}/finish", headers={**users["scorer"], "If-Match": "seven"}).status_code == 400


def test_match_clock_and_minutes(client, users, monkeypatch):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    t0 = scoring._now()
    monkeypatch.setattr(scoring, "_now", lambda: t0)
    assert post(client, users, m["id"], "clock", action="start").json()["clock_running"] is True

    monkeypatch.setattr(scoring, "_now", lambda: t0 + timedelta(minutes=23, seconds=10))
    r = event(client, users, m["id"], kind="goal", team_id=m["home_team"]["id"])
    assert r.json()["events"][0]["minute"] == 24
    assert r.json()["clock_seconds"] == 23 * 60 + 10

    r = post(client, users, m["id"], "clock", action="stop")
    assert (r.json()["clock_running"], r.json()["clock_seconds"]) == (False, 1390)
    monkeypatch.setattr(scoring, "_now", lambda: t0 + timedelta(hours=1))
    assert client.get(f"{API}/matches/{m['id']}").json()["clock_seconds"] == 1390  # stopped clock holds
    assert post(client, users, m["id"], "clock", action="set", seconds=2700).json()["clock_seconds"] == 2700
    assert post(client, users, m["id"], "clock", action="set").status_code == 400


def test_undoing_a_period_change_restores_the_previous_period(client, users):
    _, matches = live_setup(client, users)
    mid = matches[0]["id"]
    post(client, users, mid, "start")
    event(client, users, mid, kind="period", period="1st half")
    r = event(client, users, mid, kind="period", period="Half-time")
    assert r.json()["period"] == "Half-time"
    r = post(client, users, mid, f"events/{r.json()['events'][-1]['id']}/undo")
    assert r.json()["period"] == "1st half"
    assert post(client, users, mid, f"events/{r.json()['events'][-1]['id']}/undo").status_code == 409


def test_esports_counts_maps_and_has_no_clock(client, users):
    _, matches = live_setup(client, users, category="esports", sport="valorant")
    m = matches[0]
    r = post(client, users, m["id"], "start")
    assert r.json()["rules"]["key"] == "esports" and r.json()["rules"]["uses_clock"] is False
    event(client, users, m["id"], kind="period", period="Map 1 · Ascent")
    event(client, users, m["id"], kind="map_win", team_id=m["away_team"]["id"])
    r = event(client, users, m["id"], kind="map_win", team_id=m["away_team"]["id"])
    assert (r.json()["home_score"], r.json()["away_score"]) == (0, 2)
    assert event(client, users, m["id"], kind="goal", team_id=m["home_team"]["id"]).status_code == 400
    assert post(client, users, m["id"], "clock", action="start").status_code == 400


def test_basketball_points_come_in_ones_twos_and_threes(client, users):
    _, matches = live_setup(client, users, sport="basketball")
    m = matches[0]
    post(client, users, m["id"], "start")
    for value in (3, 2, 1):
        event(client, users, m["id"], kind="point", team_id=m["home_team"]["id"], value=value)
    r = event(client, users, m["id"], kind="point", team_id=m["home_team"]["id"], value=4)
    assert r.status_code == 400 and "1 or 2 or 3" in r.json()["detail"]
    assert client.get(f"{API}/matches/{m['id']}").json()["home_score"] == 6


def test_cricket_keeps_the_result_form(client, users):
    _, matches = live_setup(client, users, sport="cricket")
    r = post(client, users, matches[0]["id"], "start")
    assert r.status_code == 400 and "Enter the result" in r.json()["detail"]
    assert client.get(f"{API}/matches/{matches[0]['id']}").json()["rules"] is None


def test_knockout_draw_needs_a_winner_to_confirm(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    post(client, users, m["id"], "finish")
    r = post(client, users, m["id"], "confirm", who="org")
    assert r.status_code == 400 and "choose the winner" in r.json()["detail"]
    r = post(client, users, m["id"], "confirm", who="org", winner_team_id=m["away_team"]["id"])
    assert r.status_code == 200 and r.json()["winner_team_id"] == m["away_team"]["id"]


def test_only_finished_matches_can_be_confirmed(client, users):
    _, matches = live_setup(client, users)
    mid = matches[0]["id"]
    assert post(client, users, mid, "confirm", who="org").status_code == 409
    post(client, users, mid, "start")
    assert post(client, users, mid, "confirm", who="org").status_code == 409


def test_typed_result_is_refused_while_the_match_is_scored_live(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    r = client.post(f"{API}/matches/{m['id']}/result", json={"home_score": 2, "away_score": 0}, headers=users["org"])
    assert r.status_code == 409 and "scored live" in r.json()["detail"]


def test_league_match_scored_live_counts_in_the_table(client, users):
    tid, matches = live_setup(client, users, 3, fmt="league")
    m = matches[0]
    post(client, users, m["id"], "start")
    event(client, users, m["id"], kind="goal", team_id=m["home_team"]["id"])
    post(client, users, m["id"], "finish")
    table = client.get(f"{API}/tournaments/{tid}/standings").json()["table"]
    assert all(row["played"] == 0 for row in table)  # not counted until confirmed
    post(client, users, m["id"], "confirm", who="org")
    table = client.get(f"{API}/tournaments/{tid}/standings").json()["table"]
    leader = next(row for row in table if row["team_id"] == m["home_team"]["id"])
    assert (leader["played"], leader["points"]) == (1, 3)


def test_events_survive_a_team_edit(client, users):
    _, matches = live_setup(client, users)
    m = matches[0]
    post(client, users, m["id"], "start")
    event(client, users, m["id"], kind="goal", team_id=m["home_team"]["id"], player_id=roster(m["home_team"]["id"])[0])
    db = TestSession()
    team = db.get(Team, m["home_team"]["id"])
    for p in list(team.players):
        db.delete(p)
    db.commit()
    db.expire_all()
    e = db.query(MatchEvent).one()
    assert e.player_name == "Player 1"
    db.close()
    assert client.get(f"{API}/matches/{m['id']}").json()["events"][0]["player_name"] == "Player 1"


def test_rosters_are_only_shown_to_people_who_may_score(client, users):
    _, matches = live_setup(client, users)
    url = f"{API}/matches/{matches[0]['id']}"
    for who in ("scorer", "org"):
        body = client.get(url, headers=users[who]).json()
        assert [p["name"] for p in body["home_players"]] == ["Player 1", "Player 2", "Player 3"], who
        assert len(body["away_players"]) == 3
    for headers in (users["viewer"], users["scorer2"], {}):
        body = client.get(url, headers=headers).json()
        assert body["home_players"] == [] and body["away_players"] == []
    own_goal = next(k for k in client.get(url).json()["rules"]["kinds"] if k["kind"] == "own_goal")
    assert own_goal["for_opponent"] is True
