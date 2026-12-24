"""Net run rate and the cricket league table.

The table test uses a three-team round robin worked out by hand (20 overs = 120 balls):

    Team 1 180/6 (20.0)  beat Team 2 150 all out (17.2)
    Team 2 160/4 (20.0)  beat Team 3 120 all out (16.0)
    Team 3 141/3 (15.0)  beat Team 1 140/9 (20.0)

Everyone has one win (2 points). Bowled-out sides count as facing all 20 overs:

    Team 1: 320 runs / 40 overs = 8.000;  conceded 291 / 35 overs = 8.3143  ->  NRR -0.314
    Team 2: 310 / 40 = 7.750;             conceded 300 / 40 = 7.500         ->  NRR +0.250
    Team 3: 261 / 35 = 7.4571;            conceded 300 / 40 = 7.500         ->  NRR -0.043

So the order is Team 2, Team 3, Team 1, although run difference (+29, +10, -39) would put
Team 1 first.
"""
import pytest
from conftest import TestSession, setup_with_teams

from app.models import Match, MatchStatus
from app.services.nrr import Innings, RunRate, balls_from_overs, overs_from_balls


# ---------- overs and balls ----------
@pytest.mark.parametrize("overs, balls, written", [
    ("18.3", 111, "18.3"), ("20", 120, "20.0"), ("20.0", 120, "20.0"), ("0.5", 5, "0.5"), (7, 42, "7.0"),
])
def test_overs_are_counted_in_balls(overs, balls, written):
    assert balls_from_overs(overs) == balls
    assert overs_from_balls(balls) == written


@pytest.mark.parametrize("bad", ["18.6", "18.10", "-1", "abc", "", "1.2.3"])
def test_impossible_overs_are_refused(bad):
    with pytest.raises(ValueError):
        balls_from_overs(bad)


def test_18_point_3_overs_is_18_and_a_half():
    # 185 in 18.3 overs: 185 / 18.5 = 10.0 an over (not 185 / 18.3 = 10.11)
    rate = RunRate()
    rate.add(Innings(185, 2, balls_from_overs("18.3")), Innings(184, 10, 120), quota_balls=120)
    assert rate.runs_for * 6 / rate.balls_faced == pytest.approx(10.0)


def test_a_bowled_out_side_faced_its_full_overs():
    rate = RunRate()
    # bowled out for 100 in 12.0 overs of a 20-over match: 100 / 20 = 5.0, not 100 / 12
    rate.add(Innings(100, 10, 72), Innings(101, 1, 60), quota_balls=120)
    assert rate.balls_faced == 120
    assert rate.nrr == pytest.approx(5.0 - 101 / 10)


def test_no_overs_no_rate():
    assert RunRate().nrr is None


# ---------- the league table ----------
def play(db, tid, home_id, away_id, home, away, winner=None, no_result=False):
    """Store a completed cricket result; `home`/`away` are (runs, wickets, "overs") for each team."""
    m = db.query(Match).filter(Match.tournament_id == tid, Match.home_team_id.in_([home_id, away_id]),
                               Match.away_team_id.in_([home_id, away_id])).first()
    if m.home_team_id != home_id:
        home, away = away, home
    m.status = MatchStatus.completed
    m.no_result = no_result
    if not no_result:
        (m.home_score, m.home_wickets, hb), (m.away_score, m.away_wickets, ab) = home, away
        m.home_balls, m.away_balls = balls_from_overs(hb), balls_from_overs(ab)
    m.winner_team_id = winner
    return m


def cricket_league(client, users):
    tid, teams = setup_with_teams(client, users, 3, fmt="league", sport="cricket")
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 201, r.text
    return tid, teams


def table(client, tid):
    r = client.get(f"/api/v1/tournaments/{tid}/standings")
    assert r.status_code == 200, r.text
    return r.json()


def test_points_tie_is_broken_by_net_run_rate(client, users):
    tid, (t1, t2, t3) = cricket_league(client, users)
    db = TestSession()
    play(db, tid, t1, t2, (180, 6, "20"), (150, 10, "17.2"), winner=t1)
    play(db, tid, t2, t3, (160, 4, "20"), (120, 10, "16"), winner=t2)
    play(db, tid, t3, t1, (141, 3, "15"), (140, 9, "20"), winner=t3)
    db.commit()
    db.close()

    data = table(client, tid)
    assert data["cricket"] is True
    rows = {r["team_name"]: r for r in data["table"]}
    assert [r["team_name"] for r in data["table"]] == ["Team 2", "Team 3", "Team 1"]
    assert [r["points"] for r in data["table"]] == [2, 2, 2]
    assert rows["Team 1"]["nrr"] == -0.314
    assert rows["Team 2"]["nrr"] == 0.25
    assert rows["Team 3"]["nrr"] == -0.043
    # runs are reported in the goals columns; bowled-out innings count as 120 balls
    assert (rows["Team 1"]["goals_for"], rows["Team 1"]["goals_against"]) == (320, 291)
    assert (rows["Team 1"]["balls_faced"], rows["Team 1"]["balls_bowled"]) == (240, 210)


def test_no_result_gives_tie_points_and_no_run_rate(client, users):
    tid, (t1, t2, t3) = cricket_league(client, users)
    db = TestSession()
    play(db, tid, t1, t2, (180, 6, "20"), (150, 10, "17.2"), winner=t1)
    play(db, tid, t2, t3, None, None, no_result=True)
    db.commit()
    db.close()

    rows = {r["team_name"]: r for r in table(client, tid)["table"]}
    assert (rows["Team 2"]["played"], rows["Team 2"]["no_result"], rows["Team 2"]["points"]) == (2, 1, 1)
    assert (rows["Team 3"]["played"], rows["Team 3"]["no_result"], rows["Team 3"]["points"]) == (1, 1, 1)
    assert rows["Team 3"]["nrr"] is None  # only an abandoned match so far
    assert rows["Team 2"]["nrr"] == pytest.approx(150 / 20 - 180 / 20, abs=0.0005)
    assert rows["Team 2"]["goals_for"] == 150


def test_a_tie_counts_as_a_draw(client, users):
    tid, (t1, t2, _) = cricket_league(client, users)
    db = TestSession()
    play(db, tid, t1, t2, (150, 7, "20"), (150, 9, "20"))
    db.commit()
    db.close()
    rows = {r["team_name"]: r for r in table(client, tid)["table"]}
    assert (rows["Team 1"]["drawn"], rows["Team 1"]["points"], rows["Team 1"]["nrr"]) == (1, 1, 0.0)


def test_results_without_overs_count_for_points_only(client, users):
    """A result typed into the plain score form (runs only) still gives points."""
    tid, (t1, t2, _) = cricket_league(client, users)
    db = TestSession()
    m = play(db, tid, t1, t2, (180, 6, "20"), (150, 10, "17.2"), winner=t1)
    m.home_balls = m.away_balls = m.home_wickets = m.away_wickets = None
    db.commit()
    db.close()
    rows = {r["team_name"]: r for r in table(client, tid)["table"]}
    assert (rows["Team 1"]["points"], rows["Team 1"]["nrr"]) == (2, None)


def test_shorter_quota_changes_the_bowled_out_overs(client, users):
    tid, (t1, t2, _) = cricket_league(client, users)
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"overs_per_innings": 10}, headers=users["org"])
    assert r.status_code == 200
    db = TestSession()
    play(db, tid, t1, t2, (90, 3, "10"), (60, 10, "8"), winner=t1)
    db.commit()
    db.close()
    rows = {r["team_name"]: r for r in table(client, tid)["table"]}
    assert rows["Team 1"]["nrr"] == 3.0  # 90/10 - 60/10, the all-out side counted as 10 overs


def test_football_table_is_unchanged(client, users):
    tid, _ = setup_with_teams(client, users, 3, fmt="league")
    data = table(client, tid)
    assert data["cricket"] is False
    assert all(r["nrr"] is None for r in data["table"])
