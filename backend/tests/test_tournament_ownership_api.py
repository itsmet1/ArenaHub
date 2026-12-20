import pytest
from sqlalchemy import func, select

from app.models import (
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Tournament,
    TournamentFormat,
    User,
)
from conftest import TestSession, create_tournament


def create_organization(db, owner_username, slug, status=OrganizationStatus.active):
    owner = db.scalar(select(User).where(User.username == owner_username))
    organization = Organization(
        name=f"Organization {slug}",
        slug=slug,
        owner=owner,
        status=status,
    )
    db.add(organization)
    db.flush()
    return organization


def add_member(db, organization, username, role, status=OrganizationMemberStatus.active):
    user = db.scalar(select(User).where(User.username == username))
    member = OrganizationMember(
        organization=organization,
        user=user,
        role=role,
        status=status,
    )
    db.add(member)
    db.flush()
    return member


def create_organization_tournament(db, organization, creator_username="org"):
    creator = db.scalar(select(User).where(User.username == creator_username))
    tournament = Tournament(
        name="Organization Cup",
        sport="football",
        format=TournamentFormat.league,
        organizer=creator,
        owner_organization=organization,
    )
    db.add(tournament)
    db.commit()
    return tournament


def tournament_body(**overrides):
    return {
        "name": "Ownership Cup",
        "sport": "football",
        "format": "league",
        **overrides,
    }


def test_individual_creation_sets_creator_and_owner_and_ignores_spoofed_ids(
    client, users
):
    with TestSession() as db:
        spoofed_user_id = db.scalar(
            select(User.id).where(User.username == "org2")
        )

    response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(
            organizer_id=spoofed_user_id,
            owner_user_id=spoofed_user_id,
        ),
        headers=users["org"],
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["organizer"]["username"] == "org"
    assert result["owner_user"]["username"] == "org"
    assert result["owner_organization"] is None


def test_organization_owner_and_active_admin_can_create_organization_tournaments(
    client, users
):
    with TestSession() as db:
        organization = create_organization(db, "org", "api-create-org")
        add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
        )
        organization_id = organization.id
        db.commit()

    owner_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=organization_id),
        headers=users["org"],
    )
    admin_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(
            name="Admin-created Cup",
            owner_organization_id=organization_id,
        ),
        headers=users["cap1"],
    )

    for response, creator in (
        (owner_response, "org"),
        (admin_response, "cap1"),
    ):
        assert response.status_code == 201, response.text
        result = response.json()
        assert result["organizer"]["username"] == creator
        assert result["owner_user"] is None
        assert result["owner_organization"]["id"] == organization_id


@pytest.mark.parametrize(
    "member_role",
    [OrganizationMemberRole.manager, OrganizationMemberRole.staff],
)
def test_managers_and_staff_cannot_create_organization_tournaments(
    client, users, member_role
):
    with TestSession() as db:
        organization = create_organization(db, "org", f"no-create-{member_role.value}")
        add_member(db, organization, "cap1", member_role)
        organization_id = organization.id
        db.commit()

    response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=organization_id),
        headers=users["cap1"],
    )

    assert response.status_code == 404
    with TestSession() as db:
        assert db.scalar(select(func.count(Tournament.id))) == 0


def test_inactive_or_inaccessible_organization_is_hidden_on_creation(client, users):
    with TestSession() as db:
        suspended = create_organization(
            db,
            "org",
            "suspended-create-org",
            status=OrganizationStatus.suspended,
        )
        active = create_organization(db, "org2", "inaccessible-create-org")
        suspended_id = suspended.id
        active_id = active.id
        db.commit()

    suspended_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=suspended_id),
        headers=users["org"],
    )
    inaccessible_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=active_id),
        headers=users["org"],
    )
    platform_admin_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=active_id),
        headers=users["admin"],
    )
    missing_response = client.post(
        "/api/v1/tournaments",
        json=tournament_body(owner_organization_id=99999),
        headers=users["org"],
    )

    assert suspended_response.status_code == 404
    assert inaccessible_response.status_code == 404
    assert platform_admin_response.status_code == 404
    assert missing_response.status_code == 404


def test_mine_listing_uses_individual_and_organization_ownership_only(
    client, users
):
    individual = create_tournament(client, users["org"])
    with TestSession() as db:
        owned_organization = create_organization(db, "org", "mine-owned-org")
        other_organization = create_organization(db, "org2", "mine-member-org")
        add_member(
            db,
            other_organization,
            "org",
            OrganizationMemberRole.admin,
        )
        organization_tournament = create_organization_tournament(
            db, owned_organization
        )
        member_tournament = create_organization_tournament(
            db, other_organization, creator_username="org2"
        )
        owned_tournament_id = organization_tournament.id
        member_tournament_id = member_tournament.id

    owner_results = client.get(
        "/api/v1/tournaments?mine=true",
        headers=users["org"],
    )
    organization_owner_results = client.get(
        "/api/v1/tournaments?mine=true",
        headers=users["org2"],
    )

    assert owner_results.status_code == 200
    owner_ids = [item["id"] for item in owner_results.json()]
    assert individual["id"] in owner_ids
    assert owned_tournament_id in owner_ids
    assert member_tournament_id not in owner_ids
    assert len(owner_ids) == len(set(owner_ids))
    assert member_tournament_id in [
        item["id"] for item in organization_owner_results.json()
    ]


def test_individual_owner_can_update_and_delete(client, users):
    update_target = create_tournament(client, users["org"])
    delete_target = create_tournament(client, users["org"])

    update_response = client.patch(
        f"/api/v1/tournaments/{update_target['id']}",
        json={"name": "Updated by owner"},
        headers=users["org"],
    )
    delete_response = client.delete(
        f"/api/v1/tournaments/{delete_target['id']}",
        headers=users["org"],
    )

    assert update_response.status_code == 200
    assert update_response.json()["name"] == "Updated by owner"
    assert delete_response.status_code == 204


def test_organization_owner_and_active_admin_can_update_and_delete(client, users):
    with TestSession() as db:
        organization = create_organization(db, "org", "manage-org-api")
        add_member(db, organization, "cap1", OrganizationMemberRole.admin)
        owner_update_target = create_organization_tournament(db, organization)
        admin_update_target = create_organization_tournament(db, organization)
        owner_delete_target = create_organization_tournament(db, organization)
        admin_delete_target = create_organization_tournament(db, organization)
        owner_update_id = owner_update_target.id
        admin_update_id = admin_update_target.id
        owner_delete_id = owner_delete_target.id
        admin_delete_id = admin_delete_target.id

    owner_update = client.patch(
        f"/api/v1/tournaments/{owner_update_id}",
        json={"name": "Updated by organization owner"},
        headers=users["org"],
    )
    admin_update = client.patch(
        f"/api/v1/tournaments/{admin_update_id}",
        json={"name": "Updated by organization admin"},
        headers=users["cap1"],
    )
    owner_delete = client.delete(
        f"/api/v1/tournaments/{owner_delete_id}",
        headers=users["org"],
    )
    admin_delete = client.delete(
        f"/api/v1/tournaments/{admin_delete_id}",
        headers=users["cap1"],
    )

    assert owner_update.status_code == 200
    assert admin_update.status_code == 200
    assert owner_delete.status_code == 204
    assert admin_delete.status_code == 204


@pytest.mark.parametrize(
    ("username", "member_role"),
    [
        ("cap2", OrganizationMemberRole.manager),
        ("cap3", OrganizationMemberRole.staff),
    ],
)
def test_manager_and_staff_cannot_update_or_delete_organization_tournaments(
    client, users, username, member_role
):
    with TestSession() as db:
        organization = create_organization(db, "org", f"no-manage-{username}")
        add_member(db, organization, username, member_role)
        tournament = create_organization_tournament(db, organization)
        tournament_id = tournament.id

    update_response = client.patch(
        f"/api/v1/tournaments/{tournament_id}",
        json={"name": "Unauthorized"},
        headers=users[username],
    )
    delete_response = client.delete(
        f"/api/v1/tournaments/{tournament_id}",
        headers=users[username],
    )

    assert update_response.status_code == 403
    assert delete_response.status_code == 403


def test_former_creator_without_ownership_cannot_update_or_delete(client, users):
    with TestSession() as db:
        creator = db.scalar(select(User).where(User.username == "org"))
        owner = db.scalar(select(User).where(User.username == "org2"))
        tournament = Tournament(
            name="Transferred Cup",
            sport="football",
            format=TournamentFormat.league,
            organizer=creator,
            owner_user=owner,
        )
        db.add(tournament)
        db.commit()
        tournament_id = tournament.id

    update_response = client.patch(
        f"/api/v1/tournaments/{tournament_id}",
        json={"name": "Former creator edit"},
        headers=users["org"],
    )
    delete_response = client.delete(
        f"/api/v1/tournaments/{tournament_id}",
        headers=users["org"],
    )

    assert update_response.status_code == 403
    assert delete_response.status_code == 403


def test_platform_admin_retains_cross_tenant_update_and_delete(client, users):
    with TestSession() as db:
        organization = create_organization(db, "org", "platform-admin-org")
        update_target = create_organization_tournament(db, organization)
        delete_target = create_organization_tournament(db, organization)
        update_target_id = update_target.id
        delete_target_id = delete_target.id

    update_response = client.patch(
        f"/api/v1/tournaments/{update_target_id}",
        json={"name": "Admin update"},
        headers=users["admin"],
    )
    delete_response = client.delete(
        f"/api/v1/tournaments/{delete_target_id}",
        headers=users["admin"],
    )

    assert update_response.status_code == 200
    assert delete_response.status_code == 204


def test_suspended_organization_admin_cannot_see_its_draft_tournament(
    client, users
):
    with TestSession() as db:
        organization = create_organization(
            db,
            "org",
            "suspended-list-org",
            status=OrganizationStatus.suspended,
        )
        add_member(db, organization, "cap1", OrganizationMemberRole.admin)
        tournament = create_organization_tournament(db, organization)
        tournament_id = tournament.id

    response = client.get("/api/v1/tournaments", headers=users["cap1"])

    assert response.status_code == 200
    assert tournament_id not in [item["id"] for item in response.json()]


def test_tournament_scorers_allows_org_owner_and_admin_with_minimal_fields_and_active_only(
    client, users
):
    with TestSession() as db:
        organization = create_organization(db, "viewer", "scorer-list-org")
        add_member(db, organization, "cap1", OrganizationMemberRole.admin)
        inactive_scorer = db.scalar(select(User).where(User.username == "scorer2"))
        inactive_scorer.is_active = False
        tournament = create_organization_tournament(
            db, organization, creator_username="viewer"
        )
        tournament_id = tournament.id
        db.commit()

    for username in ("viewer", "cap1", "admin"):
        response = client.get(
            f"/api/v1/tournaments/{tournament_id}/scorers",
            headers=users[username],
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert len(payload) == 1
        assert set(payload[0].keys()) == {"id", "name", "role"}
        assert payload[0]["name"] == "scorer"
        assert payload[0]["role"] == "scorer"


def test_tournament_scorers_rejects_unauthorized_callers(client, users):
    with TestSession() as db:
        organization = create_organization(db, "viewer", "scorer-authz-org")
        add_member(db, organization, "cap2", OrganizationMemberRole.manager)
        add_member(db, organization, "cap3", OrganizationMemberRole.staff)
        add_member(
            db,
            organization,
            "cap4",
            OrganizationMemberRole.admin,
            status=OrganizationMemberStatus.invited,
        )
        tournament = create_organization_tournament(
            db, organization, creator_username="viewer"
        )
        tournament_id = tournament.id

    unauth = client.get(f"/api/v1/tournaments/{tournament_id}/scorers")
    assert unauth.status_code == 401

    for username in ("cap2", "cap3", "cap4", "org", "scorer"):
        denied = client.get(
            f"/api/v1/tournaments/{tournament_id}/scorers",
            headers=users[username],
        )
        assert denied.status_code == 403


def test_assigning_inactive_scorer_is_rejected(client, users):
    with TestSession() as db:
        organization = create_organization(db, "viewer", "inactive-scorer-org")
        tournament = create_organization_tournament(
            db, organization, creator_username="viewer"
        )
        inactive_scorer = db.scalar(select(User).where(User.username == "scorer2"))
        inactive_scorer.is_active = False
        inactive_scorer_id = inactive_scorer.id
        tournament_id = tournament.id
        db.commit()

    open_res = client.patch(
        f"/api/v1/tournaments/{tournament_id}/status",
        json={"status": "registration_open"},
        headers=users["viewer"],
    )
    assert open_res.status_code == 200
    for captain, name in (("cap7", "Alpha"), ("cap8", "Beta")):
        reg = client.post(
            f"/api/v1/tournaments/{tournament_id}/teams",
            json={"name": name, "players": [{"name": "P1"}, {"name": "P2"}]},
            headers=users[captain],
        )
        assert reg.status_code == 201
        rev = client.post(
            f"/api/v1/teams/{reg.json()['id']}/review",
            json={"decision": "approved"},
            headers=users["viewer"],
        )
        assert rev.status_code == 200
    close_res = client.patch(
        f"/api/v1/tournaments/{tournament_id}/status",
        json={"status": "registration_closed"},
        headers=users["viewer"],
    )
    assert close_res.status_code == 200
    fixtures = client.post(
        f"/api/v1/tournaments/{tournament_id}/fixtures",
        json={},
        headers=users["viewer"],
    )
    assert fixtures.status_code == 201
    match_id = fixtures.json()[0]["id"]

    assign_res = client.patch(
        f"/api/v1/matches/{match_id}",
        json={"scorer_id": inactive_scorer_id},
        headers=users["viewer"],
    )
    assert assign_res.status_code == 400


def test_unauthenticated_mine_listing_returns_401(client, users):
    create_tournament(client, users["org"])
    response = client.get("/api/v1/tournaments?mine=true")
    assert response.status_code == 401


def test_draft_tournament_teams_returns_404_for_unauthorized_callers(client, users):
    with TestSession() as db:
        organization = create_organization(db, "org", "draft-teams-org")
        add_member(db, organization, "cap2", OrganizationMemberRole.manager)
        add_member(db, organization, "cap3", OrganizationMemberRole.staff)
        add_member(db, organization, "cap1", OrganizationMemberRole.admin)
        tournament = create_organization_tournament(db, organization)
        tournament_id = tournament.id

    assert client.get(f"/api/v1/tournaments/{tournament_id}/teams").status_code == 404
    for username in ("viewer", "org2", "cap2", "cap3"):
        assert (
            client.get(
                f"/api/v1/tournaments/{tournament_id}/teams",
                headers=users[username],
            ).status_code
            == 404
        )
    for username in ("org", "cap1", "admin"):
        assert (
            client.get(
                f"/api/v1/tournaments/{tournament_id}/teams",
                headers=users[username],
            ).status_code
            == 200
        )
