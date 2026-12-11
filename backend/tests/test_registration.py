from conftest import close_registration, create_tournament, open_registration, players


def test_registration_must_be_open(client, users):
    t = create_tournament(client, users["org"])
    r = client.post(f"/api/v1/tournaments/{t['id']}/teams",
                    json={"name": "Alpha", "players": players(3)}, headers=users["cap1"])
    assert r.status_code == 400


def test_full_review_flow(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    url = f"/api/v1/tournaments/{t['id']}/teams"

    r = client.post(url, json={"name": "Alpha", "players": players(3)}, headers=users["cap1"])
    team = r.json()
    assert team["status"] == "pending"

    # Same captain can't register twice; duplicate names blocked
    assert client.post(url, json={"name": "Beta", "players": players(3)}, headers=users["cap1"]).status_code == 409
    assert client.post(url, json={"name": "alpha", "players": players(3)}, headers=users["cap2"]).status_code == 409

    # Public sees only approved teams; organizer sees all; captain sees own
    assert client.get(url).json() == []
    assert len(client.get(url, headers=users["org"]).json()) == 1
    assert len(client.get(url, headers=users["cap1"]).json()) == 1

    # Only the owner organizer can review
    review = f"/api/v1/teams/{team['id']}/review"
    assert client.post(review, json={"decision": "approved"}, headers=users["org2"]).status_code == 403
    assert client.post(review, json={"decision": "approved"}, headers=users["cap1"]).status_code == 403

    r = client.post(review, json={"decision": "changes_requested", "note": "Add jersey numbers"},
                    headers=users["org"])
    assert r.json()["status"] == "changes_requested"

    # Captain edits -> back to pending
    r = client.put(f"/api/v1/teams/{team['id']}", json={"name": "Alpha FC", "players": players(4)},
                   headers=users["cap1"])
    assert r.status_code == 200 and r.json()["status"] == "pending" and len(r.json()["players"]) == 4
    # Another captain can't edit it
    assert client.put(f"/api/v1/teams/{team['id']}", json={"name": "XY", "players": players(3)},
                      headers=users["cap2"]).status_code == 403

    r = client.post(review, json={"decision": "approved"}, headers=users["org"])
    assert r.json()["status"] == "approved"
    assert len(client.get(url).json()) == 1
    # Approved team can no longer be edited
    assert client.put(f"/api/v1/teams/{team['id']}", json={"name": "YZ", "players": players(3)},
                      headers=users["cap1"]).status_code == 400

    t2 = client.get(f"/api/v1/tournaments/{t['id']}").json()
    assert t2["approved_teams"] == 1 and t2["pending_teams"] == 0


def test_max_teams_limit(client, users):
    t = create_tournament(client, users["org"], max_teams=2)
    open_registration(client, users["org"], t["id"])
    url = f"/api/v1/tournaments/{t['id']}/teams"
    for i in (1, 2):
        assert client.post(url, json={"name": f"T{i}", "players": players(2)}, headers=users[f"cap{i}"]).status_code == 201
    assert client.post(url, json={"name": "T3", "players": players(2)}, headers=users["cap3"]).status_code == 400


def test_status_transitions(client, users):
    t = create_tournament(client, users["org"])
    url = f"/api/v1/tournaments/{t['id']}/status"
    assert client.patch(url, json={"status": "in_progress"}, headers=users["org"]).status_code == 400
    open_registration(client, users["org"], t["id"])
    close_registration(client, users["org"], t["id"])
    open_registration(client, users["org"], t["id"])  # can reopen
    assert client.patch(url, json={"status": "completed"}, headers=users["org"]).status_code == 400


def test_my_teams(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Alpha", "players": players(2)},
                headers=users["cap1"])
    r = client.get("/api/v1/teams/mine", headers=users["cap1"])
    assert [x["name"] for x in r.json()] == ["Alpha"]
    assert client.get("/api/v1/teams/mine", headers=users["viewer"]).status_code == 403
