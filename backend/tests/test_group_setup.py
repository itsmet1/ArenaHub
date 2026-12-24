"""Groups format, step 1: creating a groups tournament and changing its group settings."""
from conftest import create_tournament, open_registration, setup_with_teams


def test_groups_get_defaults(client, users):
    t = create_tournament(client, users["org"], fmt="groups")
    assert t["format"] == "groups"
    assert (t["group_count"], t["advance_per_group"]) == (2, 2)


def test_groups_keep_the_organizers_settings(client, users):
    t = create_tournament(client, users["org"], fmt="groups", max_teams=16, group_count=4, advance_per_group=1)
    assert (t["group_count"], t["advance_per_group"]) == (4, 1)


def test_other_formats_have_no_groups(client, users):
    for fmt in ("league", "knockout"):
        t = create_tournament(client, users["org"], fmt=fmt, group_count=4, advance_per_group=2)
        assert t["group_count"] is None and t["advance_per_group"] is None


def test_group_settings_must_be_sensible(client, users):
    base = {"name": "Group Cup", "sport": "football", "format": "groups", "max_teams": 32}
    for bad in ({"group_count": 1}, {"group_count": 9}, {"advance_per_group": 0}, {"advance_per_group": 5}):
        r = client.post("/api/v1/tournaments", headers=users["org"], json={**base, **bad})
        assert r.status_code == 422, bad


def test_groups_need_room_for_enough_teams(client, users):
    # 4 groups with 2 going through need at least 3 teams per group: 12.
    r = client.post("/api/v1/tournaments", headers=users["org"], json={
        "name": "Tight Cup", "sport": "football", "format": "groups", "max_teams": 8, "group_count": 4})
    assert r.status_code == 422
    assert "at least 12 teams" in r.text
    t = create_tournament(client, users["org"], fmt="groups", max_teams=12, group_count=4)
    assert t["group_count"] == 4


def test_group_settings_change_until_the_draw(client, users):
    t = create_tournament(client, users["org"], fmt="groups", max_teams=12)
    url = f"/api/v1/tournaments/{t['id']}"
    r = client.patch(url, json={"group_count": 3, "advance_per_group": 1}, headers=users["org"])
    assert r.status_code == 200 and (r.json()["group_count"], r.json()["advance_per_group"]) == (3, 1)
    r = client.patch(url, json={"group_count": None}, headers=users["org"])
    assert r.status_code == 422
    # Too many going through for the team limit, or a lower limit than the groups need.
    r = client.patch(url, json={"advance_per_group": 4}, headers=users["org"])
    assert r.status_code == 400 and "at least 15 teams" in r.text
    r = client.patch(url, json={"max_teams": 5}, headers=users["org"])
    assert r.status_code == 400
    r = client.patch(url, json={"max_teams": 6}, headers=users["org"])
    assert r.status_code == 200


def test_group_settings_only_for_the_groups_format(client, users):
    t = create_tournament(client, users["org"], fmt="league")
    r = client.patch(f"/api/v1/tournaments/{t['id']}", json={"group_count": 3}, headers=users["org"])
    assert r.status_code == 400


def test_only_the_organizer_changes_group_settings(client, users):
    t = create_tournament(client, users["org"], fmt="groups")
    r = client.patch(f"/api/v1/tournaments/{t['id']}", json={"group_count": 3}, headers=users["cap1"])
    assert r.status_code == 404  # a draft: to a captain it doesn't exist yet
    open_registration(client, users["org"], t["id"])
    r = client.patch(f"/api/v1/tournaments/{t['id']}", json={"group_count": 3}, headers=users["cap1"])
    assert r.status_code == 403


def test_group_fields_on_teams_and_matches(client, users):
    tid, team_ids = setup_with_teams(client, users, 4, fmt="league")
    team = client.get(f"/api/v1/teams/{team_ids[0]}", headers=users["cap1"]).json()
    assert team["group_label"] is None
    assert client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).status_code == 201
    m = client.get(f"/api/v1/tournaments/{tid}/matches").json()[0]
    assert (m["group_label"], m["home_from"], m["away_from"]) == (None, None, None)
