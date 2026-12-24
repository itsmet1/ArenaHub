"""Groups format, step 2: the snake draw, group round robins and the knockout bracket with empty slots."""
import itertools
import math

import pytest
from conftest import TestSession, close_registration, create_tournament, open_registration, setup_with_teams

from app.models import Team, TeamStatus, User
from app.services.groups import first_meeting_round, knockout_slots, slot_name, snake_draw


# ---------- Pure functions ----------
def test_snake_draw_spreads_the_seeds():
    groups = snake_draw(list(range(1, 9)), 2)
    assert groups == {"A": [1, 4, 5, 8], "B": [2, 3, 6, 7]}
    groups = snake_draw(list(range(1, 11)), 4)
    assert groups == {"A": [1, 8, 9], "B": [2, 7, 10], "C": [3, 6], "D": [4, 5]}


def pairs(slots):
    return [(slots[i], slots[i + 1]) for i in range(0, len(slots), 2)]


def test_two_groups_cross_over():
    assert pairs(knockout_slots(2, 2)) == [("A1", "B2"), ("B1", "A2")]
    assert pairs(knockout_slots(2, 1)) == [("A1", "B1")]


@pytest.mark.parametrize("groups,advance", [(2, 1), (2, 2), (2, 3), (3, 1), (3, 2), (4, 1), (4, 2),
                                            (4, 3), (5, 2), (6, 2), (8, 1), (8, 2)])
def test_bracket_rules(groups, advance):
    slots = knockout_slots(groups, advance)
    qualifiers = groups * advance
    assert len(slots) == 2 ** math.ceil(math.log2(qualifiers))
    codes = [c for c in slots if c]
    assert sorted(codes) == sorted(f"{chr(65 + g)}{p}" for g in range(groups) for p in range(1, advance + 1))
    # Never two teams from one group in the first knockout round.
    for home, away in pairs(slots):
        assert not (home and away and home[0] == away[0]), (home, away)
    # Byes go to the top seeds: group winners in group order (A1, B1, ...), then runners-up.
    byes = [home or away for home, away in pairs(slots) if not (home and away)]
    seed_order = sorted(codes, key=lambda c: (int(c[1:]), c[0]))
    assert sorted(byes) == sorted(seed_order[:len(byes)])
    # The top two seeds (A1, B1) can only meet in the final.
    rounds = int(math.log2(len(slots)))
    assert first_meeting_round(slots.index("A1"), slots.index("B1")) == rounds


@pytest.mark.parametrize("groups", [2, 4, 8])
def test_two_going_through_meet_their_group_only_in_the_final(groups):
    slots = knockout_slots(groups, 2)
    rounds = int(math.log2(len(slots)))
    for g in range(groups):
        label = chr(65 + g)
        assert first_meeting_round(slots.index(f"{label}1"), slots.index(f"{label}2")) == rounds


def test_slot_names():
    assert [slot_name(c) for c in ("A1", "B2", "C3", None)] == [
        "Group A winner", "Group B runner-up", "Group C 3rd", "TBD"]


# ---------- Through the API ----------
def groups_with_teams(client, users, n, **extra):
    """A closed groups tournament with n approved teams (more than there are captain accounts)."""
    t = create_tournament(client, users["org"], fmt="groups", max_teams=max(n, 8), **extra)
    open_registration(client, users["org"], t["id"])
    db = TestSession()
    captains = [db.query(User).filter_by(email=f"cap{i}@t.dev").one() for i in range(1, 9)]
    for i in range(n):
        db.add(Team(tournament_id=t["id"], name=f"Team {i + 1:02d}", captain_id=captains[i % 8].id,
                    status=TeamStatus.approved))
        db.flush()
    db.commit()
    db.close()
    close_registration(client, users["org"], t["id"])
    return t["id"]


def generate(client, users, tid, **body):
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json=body, headers=users["org"])
    assert r.status_code == 201, r.text
    return r.json()


def test_eight_teams_in_two_groups(client, users):
    tid, team_ids = setup_with_teams(client, users, 8, fmt="groups")
    matches = generate(client, users, tid)
    group_stage = [m for m in matches if m["group_label"]]
    knockout = [m for m in matches if not m["group_label"]]

    # Two groups of four: six matches each over three matchdays, both groups every matchday.
    assert len(group_stage) == 12
    assert {m["round"] for m in group_stage} == {1, 2, 3}
    for r in (1, 2, 3):
        day = [m for m in group_stage if m["round"] == r]
        assert sorted(m["group_label"] for m in day) == ["A", "A", "B", "B"]
        assert [m["position"] for m in day] == [0, 1, 2, 3]
        assert all(m["round_name"] == f"Matchday {r}" for m in day)
    teams = {t["id"]: t for t in client.get(f"/api/v1/tournaments/{tid}/teams", headers=users["org"]).json()}
    for m in group_stage:  # every group match is between two teams of that group
        assert teams[m["home_team"]["id"]]["group_label"] == teams[m["away_team"]["id"]]["group_label"] == m["group_label"]
    for label in "AB":
        members = [i for i, t in teams.items() if t["group_label"] == label]
        assert len(members) == 4
        played = {frozenset((m["home_team"]["id"], m["away_team"]["id"])) for m in group_stage if m["group_label"] == label}
        assert played == {frozenset(p) for p in itertools.combinations(members, 2)}
    # Snake draw in registration order: 1, 4, 5, 8 in A.
    assert [i for i in team_ids if teams[i]["group_label"] == "A"] == [team_ids[0], team_ids[3], team_ids[4], team_ids[7]]

    # Knockout: semi-finals A1 v B2 and B1 v A2, then the final; all empty until the groups finish.
    semis = sorted((m for m in knockout if m["round"] == 4), key=lambda m: m["position"])
    final = [m for m in knockout if m["round"] == 5]
    assert [(m["home_from"], m["away_from"]) for m in semis] == [("A1", "B2"), ("B1", "A2")]
    assert all(m["round_name"] == "Semi-finals" and m["home_team"] is None and m["away_team"] is None for m in semis)
    assert len(final) == 1 and final[0]["round_name"] == "Final"
    assert all(m["next_match_id"] == final[0]["id"] for m in semis)
    assert all(m["status"] == "scheduled" and not m["is_bye"] for m in knockout)
    assert client.get(f"/api/v1/tournaments/{tid}", headers=users["org"]).json()["status"] == "in_progress"


def test_uneven_groups(client, users):
    tid = groups_with_teams(client, users, 10, group_count=4, advance_per_group=1)
    matches = generate(client, users, tid)
    sizes = {}
    for t in client.get(f"/api/v1/tournaments/{tid}/teams", headers=users["org"]).json():
        sizes[t["group_label"]] = sizes.get(t["group_label"], 0) + 1
    assert sizes == {"A": 3, "B": 3, "C": 2, "D": 2}
    per_group = {g: sum(1 for m in matches if m["group_label"] == g) for g in "ABCD"}
    assert per_group == {"A": 3, "B": 3, "C": 1, "D": 1}
    # Groups of three need three matchdays (one team rests each time); the knockout starts after.
    assert max(m["round"] for m in matches if m["group_label"]) == 3
    semis = [m for m in matches if m["round_name"] == "Semi-finals"]
    assert {m["round"] for m in semis} == {4}
    assert sorted((m["home_from"], m["away_from"]) for m in semis) == [("A1", "D1"), ("B1", "C1")]


def test_byes_carry_the_slot_forward(client, users):
    tid = groups_with_teams(client, users, 9, group_count=3, advance_per_group=2)
    matches = generate(client, users, tid)
    knockout = [m for m in matches if not m["group_label"]]
    quarters = sorted((m for m in knockout if m["round_name"] == "Quarter-finals"), key=lambda m: m["position"])
    byes = [m for m in quarters if m["is_bye"]]
    assert [(m["home_from"], m["away_from"]) for m in byes] == [("A1", None), ("B1", None)]
    assert all(m["status"] == "completed" and m["winner_team_id"] is None for m in byes)
    by_id = {m["id"]: m for m in knockout}
    for bye in byes:  # the semi-final already knows it gets that group winner
        semi = by_id[bye["next_match_id"]]
        assert bye["home_from"] in (semi["home_from"], semi["away_from"])


def test_home_and_away_groups(client, users):
    tid, _ = setup_with_teams(client, users, 6, fmt="groups")
    matches = generate(client, users, tid, double_round_robin=True)
    group_stage = [m for m in matches if m["group_label"]]
    assert len(group_stage) == 12  # two groups of three, each pair twice
    assert max(m["round"] for m in group_stage) == 6


def test_too_few_teams_for_the_groups(client, users):
    tid, _ = setup_with_teams(client, users, 5, fmt="groups")  # 2 groups x 2 need 6
    r = client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"])
    assert r.status_code == 400 and "need at least 6 approved teams; 5 are approved" in r.text
    assert client.get(f"/api/v1/tournaments/{tid}/matches").json() == []


def test_reset_clears_the_draw(client, users):
    tid, _ = setup_with_teams(client, users, 6, fmt="groups")
    generate(client, users, tid)
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"group_count": 3}, headers=users["org"])
    assert r.status_code == 400  # drawn: reset first
    assert client.delete(f"/api/v1/tournaments/{tid}/fixtures", headers=users["org"]).status_code == 204
    teams = client.get(f"/api/v1/tournaments/{tid}/teams", headers=users["org"]).json()
    assert all(t["group_label"] is None for t in teams)
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"group_count": 2, "advance_per_group": 1}, headers=users["org"])
    assert r.status_code == 200
    matches = generate(client, users, tid, shuffle=True)
    assert [m["round_name"] for m in matches if not m["group_label"]] == ["Final"]
