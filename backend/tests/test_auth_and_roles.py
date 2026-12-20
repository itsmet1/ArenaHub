import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import (
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    Tournament,
    TournamentFormat,
    User,
)
from app.routers.common import (
    TournamentCapability,
    has_tournament_permission,
    is_owner,
    require_owner,
)
from conftest import TestSession, create_tournament, players


def create_organization_tournament(db, owner_name, creator_name=None):
    owner = db.scalar(select(User).where(User.username == owner_name))
    creator = db.scalar(
        select(User).where(User.username == (creator_name or owner_name))
    )
    organization = Organization(
        name="Authorization Org",
        slug=f"authorization-org-{owner.id}",
        owner=owner,
        status=OrganizationStatus.active,
    )
    db.add(organization)
    db.flush()
    tournament = Tournament(
        name="Authorization Cup",
        sport="football",
        format=TournamentFormat.league,
        organizer=creator,
        owner_organization=organization,
    )
    db.add(tournament)
    db.commit()
    return organization, tournament


def add_organization_member(db, organization, username, role, member_status):
    member = OrganizationMember(
        organization=organization,
        user_id=db.scalar(select(User.id).where(User.username == username)),
        role=role,
        status=member_status,
    )
    db.add(member)
    db.flush()
    return member


def assert_capabilities(db, user, tournament, expected):
    for capability in TournamentCapability:
        assert has_tournament_permission(
            db,
            user,
            tournament,
            capability,
        ) is (capability in expected)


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
    r = client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_open"},
                     headers=users["org2"])
    assert r.status_code == 403
    # Admin can
    r = client.patch(f"/api/v1/tournaments/{t['id']}/status", json={"status": "registration_open"},
                     headers=users["admin"])
    assert r.status_code == 200


def test_individual_owner_has_all_tournament_capabilities(client, users):
    created = create_tournament(client, users["org"])
    with TestSession() as db:
        tournament = db.get(Tournament, created["id"])
        owner = db.scalar(select(User).where(User.username == "org"))

        assert tournament.owner_user_id == owner.id
        assert is_owner(owner, tournament)
        require_owner(owner, tournament)
        assert_capabilities(db, owner, tournament, set(TournamentCapability))


def test_creator_does_not_keep_ownership_after_individual_transfer(users):
    with TestSession() as db:
        creator = db.scalar(select(User).where(User.username == "org"))
        owner = db.scalar(select(User).where(User.username == "org2"))
        tournament = Tournament(
            name="Transferred Individual Cup",
            sport="football",
            format=TournamentFormat.league,
            organizer=creator,
            owner_user=owner,
        )
        db.add(tournament)
        db.commit()

        assert tournament.organizer_id == creator.id
        assert tournament.owner_user_id == owner.id
        assert not is_owner(creator, tournament)
        assert is_owner(owner, tournament)
        assert_capabilities(db, creator, tournament, set())
        with pytest.raises(HTTPException) as error:
            require_owner(creator, tournament)
        assert error.value.status_code == 403
        assert error.value.detail == "Only this tournament's organizer can do this"


def test_organization_owner_has_all_tournament_capabilities(users):
    with TestSession() as db:
        organization, tournament = create_organization_tournament(
            db,
            "org",
            creator_name="org2",
        )
        owner = db.scalar(select(User).where(User.username == "org"))

        assert tournament.organizer.username == "org2"
        assert tournament.owner_organization_id == organization.id
        assert is_owner(owner, tournament)
        assert_capabilities(db, owner, tournament, set(TournamentCapability))


def test_active_organization_admin_has_all_tournament_capabilities(users):
    with TestSession() as db:
        organization, tournament = create_organization_tournament(db, "org")
        admin = add_organization_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        ).user
        assert_capabilities(db, admin, tournament, set(TournamentCapability))
        assert is_owner(admin, tournament)


def test_active_organization_manager_has_limited_capabilities(users):
    allowed = {
        TournamentCapability.manage_registrations,
        TournamentCapability.view_management,
    }
    with TestSession() as db:
        organization, tournament = create_organization_tournament(db, "org")
        manager = add_organization_member(
            db,
            organization,
            "cap2",
            OrganizationMemberRole.manager,
            OrganizationMemberStatus.active,
        ).user
        assert_capabilities(db, manager, tournament, allowed)
        assert not is_owner(manager, tournament)


def test_active_organization_staff_can_only_view_management_data(users):
    with TestSession() as db:
        organization, tournament = create_organization_tournament(db, "org")
        staff = add_organization_member(
            db,
            organization,
            "cap3",
            OrganizationMemberRole.staff,
            OrganizationMemberStatus.active,
        ).user
        assert_capabilities(
            db,
            staff,
            tournament,
            {TournamentCapability.view_management},
        )
        assert not is_owner(staff, tournament)


@pytest.mark.parametrize(
    "member_role",
    [
        OrganizationMemberRole.admin,
        OrganizationMemberRole.manager,
        OrganizationMemberRole.staff,
    ],
)
@pytest.mark.parametrize(
    "member_status",
    [
        OrganizationMemberStatus.invited,
        OrganizationMemberStatus.suspended,
    ],
)
def test_invited_and_suspended_members_get_no_tournament_capabilities(
    users, member_role, member_status
):
    with TestSession() as db:
        organization, tournament = create_organization_tournament(db, "org")
        member = add_organization_member(
            db,
            organization,
            "cap4",
            member_role,
            member_status,
        )
        assert_capabilities(db, member.user, tournament, set())
        assert not is_owner(member.user, tournament)


def test_unrelated_global_organizer_gets_no_organization_capabilities(users):
    with TestSession() as db:
        _, tournament = create_organization_tournament(
            db,
            "org",
            creator_name="org2",
        )
        unrelated_organizer = db.scalar(
            select(User).where(User.username == "org2")
        )
        assert unrelated_organizer.role == Role.organizer
        assert_capabilities(db, unrelated_organizer, tournament, set())


def test_suspended_organization_grants_no_derived_capabilities(users):
    with TestSession() as db:
        organization, tournament = create_organization_tournament(db, "org")
        admin = add_organization_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        ).user
        organization.status = OrganizationStatus.suspended
        db.commit()

        assert_capabilities(db, admin, tournament, set())
        assert not is_owner(admin, tournament)


def test_platform_admin_retains_cross_tenant_owner_permissions(users):
    with TestSession() as db:
        _, tournament = create_organization_tournament(db, "org")
        admin = db.scalar(select(User).where(User.username == "admin"))

        assert is_owner(admin, tournament)
        require_owner(admin, tournament)
        assert_capabilities(db, admin, tournament, set(TournamentCapability))


def test_scorer_role_does_not_grant_tournament_owner_score_override(client, users):
    created = create_tournament(client, users["org"])
    with TestSession() as db:
        tournament = db.get(Tournament, created["id"])
        scorer = db.scalar(select(User).where(User.username == "scorer"))

        assert scorer.role == Role.scorer
        assert not has_tournament_permission(
            db,
            scorer,
            tournament,
            TournamentCapability.override_scores,
        )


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


def test_passwords_over_72_bytes_are_rejected_without_500(client, users):
    long_ascii = "a" * 73
    long_utf8 = "é" * 37  # 74 UTF-8 bytes, < 72 chars
    for password in (long_ascii, long_utf8):
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Long Password",
                "username": "longpassuser",
                "email": "longpass@t.dev",
                "password": password,
                "role": "viewer",
            },
        )
        assert reg.status_code == 422
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@t.dev", "password": password},
        )
        assert login.status_code == 401


def test_organizer_scorer_listing_excludes_inactive_scorers(client, users):
    with TestSession() as db:
        inactive = db.scalar(select(User).where(User.username == "scorer2"))
        inactive.is_active = False
        db.commit()

    r = client.get("/api/v1/users?role=scorer", headers=users["org"])
    assert r.status_code == 200
    assert [u["email"] for u in r.json()] == ["scorer@t.dev"]
