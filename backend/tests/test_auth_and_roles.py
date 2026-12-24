from conftest import create_tournament, players


def test_register_login_and_me(client):
    r = client.post("/api/v1/auth/register",
                    json={"name": "Eve", "username": "eve.play", "email": "Eve@Test.dev", "password": "secret1", "role": "captain"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "captain"
    assert r.json()["user"]["email"] == "eve@test.dev"

    r = client.post("/api/v1/auth/login", json={"email": "eve@test.dev", "password": "secret1"})
    token = r.json()["access_token"]
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.json()["name"] == "Eve"


def test_register_as_player(client):
    r = client.post("/api/v1/auth/register",
                    json={"name": "Player One", "username": "player.one",
                          "email": "player@test.dev", "password": "secret1", "role": "player"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "player"


def test_duplicate_email_and_wrong_password(client):
    body = {"name": "Eve", "username": "eve.play", "email": "eve@test.dev", "password": "secret1"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    duplicate_username = {**body, "email": "other@test.dev", "username": "EVE.PLAY"}
    assert client.post("/api/v1/auth/register", json=duplicate_username).status_code == 409
    r = client.post("/api/v1/auth/login", json={"email": "eve@test.dev", "password": "nope123"})
    assert r.status_code == 401


def test_cannot_self_register_as_organizer_or_admin(client):
    for role in ["organizer", "admin", "scorer"]:
        r = client.post("/api/v1/auth/register",
                        json={"name": "X", "email": f"{role}@t.dev", "password": "secret1", "role": role})
        assert r.status_code == 422


def test_bad_token_rejected(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_captain_can_lookup_account_by_username(client, users):
    r = client.get("/api/v1/users/lookup?username=cap", headers=users["cap1"])
    assert r.status_code == 200
    assert len(r.json()) == 8
    assert r.json()[0]["username"] == "cap1"


def test_only_organizers_create_tournaments(client, users):
    body = {"name": "Cup", "sport": "football", "format": "knockout"}
    for who in ["viewer", "cap1", "scorer"]:
        assert client.post("/api/v1/tournaments", json=body, headers=users[who]).status_code == 403
    assert client.post("/api/v1/tournaments", json=body, headers=users["org"]).status_code == 201
    assert client.post("/api/v1/tournaments", json=body, headers=users["admin"]).status_code == 201


def test_other_organizer_cannot_manage_my_tournament(client, users):
    t = create_tournament(client, users["org"])
    # While it's a draft, another organizer can't even tell it exists.
    r = client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_open"},
                     headers=users["org2"])
    assert r.status_code == 404
    # Admin can
    r = client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_open"},
                     headers=users["admin"])
    assert r.status_code == 200
    # Once it's public, the other organizer sees it but still can't manage it.
    r = client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_closed"},
                     headers=users["org2"])
    assert r.status_code == 403


def test_drafts_hidden_from_public(client, users):
    t = create_tournament(client, users["org"])
    assert client.get(f"/api/v1/tournaments/{t['id']}").status_code == 404
    assert client.get("/api/v1/tournaments").json() == []
    assert client.get(f"/api/v1/tournaments/{t['id']}", headers=users["org"]).status_code == 200


def test_admin_changes_roles(client, users):
    users_list = client.get("/api/v1/users", headers=users["admin"]).json()
    viewer = next(u for u in users_list if u["email"] == "viewer@t.dev")
    r = client.patch(f"/api/v1/users/{viewer['id']}/role", json={"role": "scorer"}, headers=users["admin"])
    assert r.status_code == 200 and r.json()["role"] == "scorer"
    # non-admins can't
    r = client.patch(f"/api/v1/users/{viewer['id']}/role", json={"role": "admin"}, headers=users["org"])
    assert r.status_code == 403


def test_organizer_can_only_list_scorers(client, users):
    assert client.get("/api/v1/users", headers=users["org"]).status_code == 403
    r = client.get("/api/v1/users?role=scorer", headers=users["org"])
    assert r.status_code == 200
    assert {u["email"] for u in r.json()} == {"scorer@t.dev", "scorer2@t.dev"}


def test_squad_size_validation(client, users):
    t = create_tournament(client, users["org"], min_squad=3, max_squad=4)
    client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_open"},
                 headers=users["org"])
    url = f"/api/v1/tournaments/{t['id']}/teams"
    assert client.post(url, json={"name": "A", "players": players(2)}, headers=users["cap1"]).status_code in (400, 422)
    assert client.post(url, json={"name": "Alpha", "players": players(5)}, headers=users["cap1"]).status_code == 400
    assert client.post(url, json={"name": "Alpha", "players": players(3)}, headers=users["cap1"]).status_code == 201
