"""Following tournaments, step 1: following, unfollowing, counts and the followed list."""
from sqlalchemy import func, select

from conftest import TestSession, create_tournament, open_registration
from app.models import TournamentFollow


def follow(client, headers, tid, method="put"):
    return getattr(client, method)(f"/api/v1/tournaments/{tid}/follow", headers=headers)


def open_tournament(client, users, **extra):
    t = create_tournament(client, users["org"], **extra)
    open_registration(client, users["org"], t["id"])
    return t["id"]


def follow_rows():
    with TestSession() as db:
        return db.scalar(select(func.count()).select_from(TournamentFollow))


def test_follow_and_unfollow(client, users):
    tid = open_tournament(client, users)
    r = follow(client, users["viewer"], tid)
    assert r.status_code == 200, r.text
    assert (r.json()["following"], r.json()["followers"]) == (True, 1)
    r = follow(client, users["viewer"], tid, "delete")
    assert r.status_code == 200, r.text
    assert (r.json()["following"], r.json()["followers"]) == (False, 0)


def test_following_twice_keeps_one_row(client, users):
    tid = open_tournament(client, users)
    for _ in range(2):
        assert follow(client, users["viewer"], tid).json()["followers"] == 1
    assert follow_rows() == 1
    for _ in range(2):  # unfollowing when not following is fine too
        r = follow(client, users["viewer"], tid, "delete")
        assert r.status_code == 200 and r.json()["followers"] == 0


def test_any_role_can_follow(client, users):
    tid = open_tournament(client, users)
    for who in ("viewer", "cap1", "scorer", "org2", "org", "admin"):
        assert follow(client, users[who], tid).status_code == 200, who
    assert follow(client, users["viewer"], tid).json()["followers"] == 6


def test_signed_out_cannot_follow(client, users):
    tid = open_tournament(client, users)
    assert client.put(f"/api/v1/tournaments/{tid}/follow").status_code == 401
    assert client.delete(f"/api/v1/tournaments/{tid}/follow").status_code == 401
    assert client.get("/api/v1/tournaments?following=true").status_code == 401


def test_drafts_cannot_be_followed(client, users):
    t = create_tournament(client, users["org"])
    assert follow(client, users["viewer"], t["id"]).status_code == 404
    assert follow(client, users["viewer"], t["id"], "delete").status_code == 404
    r = follow(client, users["org"], t["id"])
    assert r.status_code == 400 and "before following" in r.text
    assert follow(client, users["viewer"], 9999).status_code == 404


def test_counts_on_list_and_detail(client, users):
    a = open_tournament(client, users, name="Alpha Cup")
    b = open_tournament(client, users, name="Beta Cup")
    for who in ("viewer", "cap1", "cap2"):
        follow(client, users[who], a)
    follow(client, users["cap1"], b)

    def by_name(headers=None):
        return {t["name"]: (t["followers"], t["following"])
                for t in client.get("/api/v1/tournaments", headers=headers).json()}

    assert by_name(users["viewer"]) == {"Alpha Cup": (3, True), "Beta Cup": (1, False)}
    assert by_name(users["cap1"]) == {"Alpha Cup": (3, True), "Beta Cup": (1, True)}
    assert by_name() == {"Alpha Cup": (3, False), "Beta Cup": (1, False)}
    detail = client.get(f"/api/v1/tournaments/{b}", headers=users["cap1"]).json()
    assert (detail["followers"], detail["following"]) == (1, True)
    # Organizer views see the count too, and stay correct after an update.
    r = client.patch(f"/api/v1/tournaments/{a}", json={"venue": "Main field"}, headers=users["org"])
    assert (r.json()["followers"], r.json()["following"]) == (3, False)


def test_following_filter_lists_only_what_you_follow(client, users):
    a = open_tournament(client, users, name="Alpha Cup")
    open_tournament(client, users, name="Beta Cup")
    follow(client, users["viewer"], a)
    r = client.get("/api/v1/tournaments?following=true", headers=users["viewer"])
    assert [t["name"] for t in r.json()] == ["Alpha Cup"]
    assert client.get("/api/v1/tournaments?following=true", headers=users["cap1"]).json() == []


def test_follows_keep_working_as_the_tournament_moves_on(client, users):
    tid = open_tournament(client, users)
    follow(client, users["viewer"], tid)
    r = client.patch(f"/api/v1/tournaments/{tid}/status", json={"status": "registration_closed"},
                     headers=users["org"])
    assert r.json()["followers"] == 1
    assert follow(client, users["viewer"], tid, "delete").json()["followers"] == 0


def test_deleting_a_tournament_removes_its_follows(client, users):
    # Only drafts can be deleted and drafts can't be followed, so add the row directly.
    t = create_tournament(client, users["org"])
    with TestSession() as db:
        db.add(TournamentFollow(user_id=1, tournament_id=t["id"]))
        db.commit()
    assert client.delete(f"/api/v1/tournaments/{t['id']}", headers=users["org"]).status_code == 204
    assert follow_rows() == 0
