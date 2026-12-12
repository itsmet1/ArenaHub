"""Regression tests for issues found when rescuing the reusable-teams branch (tanjim)."""
from conftest import create_tournament, open_registration

from app.services.usernames import username_from_email

API = "/api/v1"


def make_reusable(client, headers, name="Lions", usernames=("cap1",)):
    r = client.post(f"{API}/teams", json={"name": name, "players": [{"username": u} for u in usernames]},
                    headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_username_lookup_does_not_expose_emails(client, users):
    r = client.get(f"{API}/users/lookup?username=ca", headers=users["cap1"])
    assert r.status_code == 200
    assert r.json(), "expected matches"
    for u in r.json():
        assert set(u) == {"id", "name", "username"}, u
        assert "email" not in u


def test_captain_can_delete_reusable_team(client, users):
    team = make_reusable(client, users["cap1"], usernames=("cap1", "cap2"))
    # cap2 was invited; their invitation should disappear with the team
    assert any(n["type"] == "team_invitation" for n in client.get(f"{API}/notifications", headers=users["cap2"]).json())

    assert client.delete(f"{API}/teams/{team['id']}", headers=users["cap3"]).status_code == 403
    assert client.delete(f"{API}/teams/{team['id']}", headers=users["cap1"]).status_code == 204
    assert client.get(f"{API}/teams/mine", headers=users["cap1"]).json() == []
    assert not any(n["type"] == "team_invitation" for n in client.get(f"{API}/notifications", headers=users["cap2"]).json())


def test_deleting_reusable_team_keeps_its_tournament_registrations(client, users):
    team = make_reusable(client, users["cap1"])
    t = create_tournament(client, users["org"], min_squad=1, max_squad=10)
    open_registration(client, users["org"], t["id"])
    reg = client.post(f"{API}/tournaments/{t['id']}/teams", json={"team_id": team["id"]}, headers=users["cap1"]).json()

    assert client.delete(f"{API}/teams/{team['id']}", headers=users["cap1"]).status_code == 204
    kept = client.get(f"{API}/teams/{reg['id']}", headers=users["cap1"]).json()
    assert kept["source_team_id"] is None
    assert len(kept["players"]) == 1


def test_my_teams_lists_reusable_teams_and_registrations(client, users):
    team = make_reusable(client, users["cap1"])
    t = create_tournament(client, users["org"], min_squad=1, max_squad=10)
    open_registration(client, users["org"], t["id"])
    client.post(f"{API}/tournaments/{t['id']}/teams", json={"team_id": team["id"]}, headers=users["cap1"])

    mine = client.get(f"{API}/teams/mine", headers=users["cap1"]).json()
    assert [x["tournament_id"] for x in mine] == [None, t["id"]]  # reusable first, then registrations
    assert mine[1]["status"] == "pending"  # captains see each registration's review status


def test_answered_invitations_do_not_link_to_missing_pages(client, users):
    accept_team = make_reusable(client, users["cap1"], name="Accepted", usernames=("cap2",))
    decline_team = make_reusable(client, users["cap1"], name="Declined", usernames=("cap3",))
    client.post(f"{API}/teams/invitations/{accept_team['players'][0]['id']}/accept", headers=users["cap2"])
    client.post(f"{API}/teams/invitations/{decline_team['players'][0]['id']}/decline", headers=users["cap3"])

    for who in ("cap2", "cap3"):
        answered = client.get(f"{API}/notifications", headers=users[who]).json()[0]
        assert answered["type"] in ("team_invitation_accepted", "team_invitation_declined")
        assert answered["link"] is None
    # the captain's notification points at the edit page, which exists
    captain = client.get(f"{API}/notifications", headers=users["cap1"]).json()
    assert {n["link"] for n in captain} == {f"/teams/{accept_team['id']}/edit", f"/teams/{decline_team['id']}/edit"}


def test_reviewing_a_reusable_team_is_rejected(client, users):
    team = make_reusable(client, users["cap1"])
    r = client.post(f"{API}/teams/{team['id']}/review", json={"decision": "approved"}, headers=users["admin"])
    assert r.status_code == 400
    assert r.json()["detail"] == "Reusable teams cannot be reviewed"


def test_username_from_email_rules():
    taken: set[str] = set()
    assert username_from_email("cs@uiu.ac.bd", taken) == "cs_user"  # padded to the 3-char minimum
    assert username_from_email("CS@other.org", taken) == "CS_user2"  # case-insensitive uniqueness
    assert username_from_email("rahim+test@x.com", taken) == "rahimtest"  # disallowed chars removed
    assert username_from_email("@x.com", taken) == "user"
    long = username_from_email("a" * 40 + "@x.com", taken)
    assert len(long) == 30
    assert len(username_from_email("a" * 40 + "@y.com", taken)) == 30  # suffix fits within 30
