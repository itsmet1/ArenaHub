"""Sprint 4, step 1: match events and the live/finished statuses at the model level."""
from conftest import TestSession, setup_with_teams

from app.models import Match, MatchEvent, MatchStatus, Team

API = "/api/v1"


def set_status(match_id: int, status: MatchStatus) -> None:
    db = TestSession()
    db.get(Match, match_id).status = status
    db.commit()
    db.close()


def first_round(client, users, n=4):
    tid, _ = setup_with_teams(client, users, n)
    matches = client.post(f"{API}/tournaments/{tid}/fixtures", json={}, headers=users["org"]).json()
    return tid, matches


def test_new_match_defaults_and_events_keep_their_order(client, users):
    _, matches = first_round(client, users, 2)
    db = TestSession()
    m = db.get(Match, matches[0]["id"])
    assert (m.status, m.version, m.clock_seconds, m.period) == (MatchStatus.scheduled, 0, 0, None)
    team = db.get(Team, m.home_team_id)
    player = team.players[0]
    m.events.append(MatchEvent(seq=2, kind="goal", team_id=team.id, player_id=player.id, player_name=player.name))
    m.events.append(MatchEvent(seq=1, kind="period", period="1H"))
    db.commit()
    db.expire_all()
    assert [(e.seq, e.kind) for e in db.get(Match, m.id).events] == [(1, "period"), (2, "goal")]
    assert db.get(Match, m.id).events[1].player_name == player.name
    db.close()


def test_api_reports_the_new_statuses(client, users):
    tid, matches = first_round(client, users, 2)
    set_status(matches[0]["id"], MatchStatus.live)
    listed = client.get(f"{API}/tournaments/{tid}/matches").json()
    assert listed[0]["status"] == "live"


def test_fixtures_cannot_be_reset_once_a_match_is_live(client, users):
    tid, matches = first_round(client, users, 4)
    set_status(matches[0]["id"], MatchStatus.live)
    r = client.delete(f"{API}/tournaments/{tid}/fixtures", headers=users["org"])
    assert r.status_code == 400 and "started" in r.json()["detail"]
    set_status(matches[0]["id"], MatchStatus.finished)
    assert client.delete(f"{API}/tournaments/{tid}/fixtures", headers=users["org"]).status_code == 400


def test_result_correction_blocked_once_the_next_round_has_started(client, users):
    tid, matches = first_round(client, users, 4)
    semis = [m for m in matches if m["round"] == 1]
    for m in semis:
        h = m["home_team"]["id"]
        r = client.post(f"{API}/matches/{m['id']}/result",
                        json={"home_score": 1, "away_score": 0, "winner_team_id": h}, headers=users["org"])
        assert r.status_code == 200, r.text
    final = next(m for m in matches if m["round"] == 2)
    set_status(final["id"], MatchStatus.live)
    r = client.post(f"{API}/matches/{semis[0]['id']}/result",
                    json={"home_score": 0, "away_score": 2, "winner_team_id": None}, headers=users["org"])
    assert r.status_code == 409 and "already started" in r.json()["detail"]


def test_deleting_a_match_removes_its_events(client, users):
    """Only draft tournaments (which have no matches) can be deleted, so this is a safety net."""
    _, matches = first_round(client, users, 2)
    db = TestSession()
    m = db.get(Match, matches[0]["id"])
    m.events.append(MatchEvent(seq=1, kind="period", period="1H"))
    db.commit()
    db.delete(m)
    db.commit()
    assert db.query(MatchEvent).count() == 0
    db.close()
