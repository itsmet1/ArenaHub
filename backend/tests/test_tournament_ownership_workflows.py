import pytest
from sqlalchemy import select

from app.models import (
    Match,
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Team,
    Tournament,
    TournamentFormat,
    TournamentStatus,
    User,
)
from conftest import (
    TestSession,
    close_registration,
    create_tournament,
    open_registration,
    players,
)


def create_organization_tournament(
    client,
    users,
    slug,
    memberships=(),
    *,
    fmt="knockout",
    organizer="org",
    status=OrganizationStatus.active,
):
    with TestSession() as db:
        owner = db.scalar(select(User).where(User.username == "org"))
        organization = Organization(
            name=f"Workflow {slug}",
            slug=slug,
            owner=owner,
            status=status,
        )
        db.add(organization)
        db.flush()
        for username, role, member_status in memberships:
            member_user = db.scalar(select(User).where(User.username == username))
            db.add(
                OrganizationMember(
                    organization=organization,
                    user=member_user,
                    role=role,
                    status=member_status,
                )
            )
        organization_id = organization.id
        db.commit()

    created = client.post(
        "/api/v1/tournaments",
        json={
            "name": f"Tournament {slug}",
            "sport": "football",
            "format": fmt,
            "owner_organization_id": organization_id,
        },
        headers=users[organizer],
    )
    assert created.status_code == 201, created.text
    return created.json()["id"], organization_id


def setup_open_registration(client, users, slug, memberships=()):
    tournament_id, organization_id = create_organization_tournament(
        client,
        users,
        slug,
        memberships,
    )
    open_registration(client, users["org"], tournament_id)
    return tournament_id, organization_id


def register_team(client, users, tournament_id, captain, name):
    response = client.post(
        f"/api/v1/tournaments/{tournament_id}/teams",
        json={"name": name, "players": players(3)},
        headers=users[captain],
    )
    assert response.status_code == 201, response.text
    return response.json()


def setup_org_fixtures(client, users, slug="org-fixtures", extra_memberships=()):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        slug,
        memberships=(
            ("cap1", OrganizationMemberRole.admin, OrganizationMemberStatus.active),
            ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
            ("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),
        ) + extra_memberships,
    )
    for captain, name in (("cap7", "Fixture Alpha"), ("cap8", "Fixture Beta")):
        team = register_team(client, users, tournament_id, captain, name)
        reviewed = client.post(
            f"/api/v1/teams/{team['id']}/review",
            json={"decision": "approved"},
            headers=users["org"],
        )
        assert reviewed.status_code == 200, reviewed.text
    close_registration(client, users["org"], tournament_id)
    return tournament_id


@pytest.mark.parametrize(
    ("reviewer", "membership"),
    [
        ("org", None),
        (
            "cap1",
            ("cap1", OrganizationMemberRole.admin, OrganizationMemberStatus.active),
        ),
        (
            "cap2",
            ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
        ),
    ],
)
def test_owner_admin_and_manager_can_manage_registration_approvals(
    client, users, reviewer, membership
):
    memberships = (membership,) if membership else ()
    tournament_id, _ = setup_open_registration(
        client,
        users,
        f"review-{reviewer}",
        memberships,
    )
    team = register_team(client, users, tournament_id, "cap7", "Approval Team")

    response = client.post(
        f"/api/v1/teams/{team['id']}/review",
        json={"decision": "approved"},
        headers=users[reviewer],
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"


def test_manager_can_approve_and_reject_teams(client, users):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        "manager-review-decisions",
        (("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),),
    )
    approved = register_team(client, users, tournament_id, "cap7", "Manager Approved")
    rejected = register_team(client, users, tournament_id, "cap8", "Manager Rejected")

    approve_response = client.post(
        f"/api/v1/teams/{approved['id']}/review",
        json={"decision": "approved"},
        headers=users["cap2"],
    )
    reject_response = client.post(
        f"/api/v1/teams/{rejected['id']}/review",
        json={"decision": "rejected"},
        headers=users["cap2"],
    )

    assert approve_response.status_code == 200
    assert approve_response.json()["status"] == "approved"
    assert reject_response.status_code == 200
    assert reject_response.json()["status"] == "rejected"


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_staff_cannot_approve_or_reject_registrations(client, users, decision):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        f"staff-review-{decision}",
        (("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),),
    )
    team = register_team(client, users, tournament_id, "cap7", "Staff Restricted")

    response = client.post(
        f"/api/v1/teams/{team['id']}/review",
        json={"decision": decision},
        headers=users["cap3"],
    )

    assert response.status_code == 403


def test_captain_registration_and_withdrawal_remain_available(client, users):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        "captain-withdrawal",
    )
    team = register_team(client, users, tournament_id, "cap7", "Captain Withdrawal")

    response = client.delete(
        f"/api/v1/teams/{team['id']}",
        headers=users["cap7"],
    )

    assert response.status_code == 204
    with TestSession() as db:
        assert db.get(Team, team["id"]) is None


def test_manager_can_remove_registration_but_staff_cannot(client, users):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        "registration-removal",
        (
            ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
            ("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),
        ),
    )
    team = register_team(client, users, tournament_id, "cap7", "Managed Registration")

    staff_response = client.delete(
        f"/api/v1/teams/{team['id']}",
        headers=users["cap3"],
    )
    manager_response = client.delete(
        f"/api/v1/teams/{team['id']}",
        headers=users["cap2"],
    )

    assert staff_response.status_code == 403
    assert manager_response.status_code == 204


def test_organization_managers_and_staff_can_view_registration_data(client, users):
    tournament_id, _ = setup_open_registration(
        client,
        users,
        "view-registrations",
        (
            ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
            ("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),
        ),
    )
    team = register_team(client, users, tournament_id, "cap7", "Visible Pending")

    for username in ("cap2", "cap3"):
        tournament_teams = client.get(
            f"/api/v1/tournaments/{tournament_id}/teams",
            headers=users[username],
        )
        team_detail = client.get(
            f"/api/v1/teams/{team['id']}",
            headers=users[username],
        )
        assert [item["id"] for item in tournament_teams.json()] == [team["id"]]
        assert team_detail.status_code == 200


def test_fixture_creation_and_scheduling_follow_fixture_capability(client, users):
    tournament_id = setup_org_fixtures(client, users)
    fixture_url = f"/api/v1/tournaments/{tournament_id}/fixtures"

    for username in ("cap2", "cap3"):
        denied = client.post(fixture_url, json={}, headers=users[username])
        assert denied.status_code == 403

    created = client.post(fixture_url, json={}, headers=users["org"])
    assert created.status_code == 201, created.text
    match = created.json()[0]
    match_url = f"/api/v1/matches/{match['id']}"

    for username in ("cap2", "cap3"):
        assert client.get(
            f"/api/v1/tournaments/{tournament_id}/matches",
            headers=users[username],
        ).status_code == 200
        denied = client.patch(
            match_url,
            json={"scheduled_at": "2027-01-05 15:00"},
            headers=users[username],
        )
        assert denied.status_code == 403

    admin_update = client.patch(
        match_url,
        json={"scheduled_at": "2027-01-05 15:00"},
        headers=users["cap1"],
    )
    assert admin_update.status_code == 200
    assert admin_update.json()["scheduled_at"] == "2027-01-05 15:00"
    assert client.delete(fixture_url, headers=users["cap2"]).status_code == 403


@pytest.mark.parametrize(
    ("username", "role", "member_status"),
    [
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.invited),
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.suspended),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.invited),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.suspended),
    ],
)
def test_inactive_members_cannot_use_protected_tournament_operations(
    client, users, username, role, member_status
):
    tournament_id = setup_org_fixtures(
        client,
        users,
        slug=f"inactive-{username}-{member_status.value}",
        extra_memberships=((username, role, member_status),),
    )
    team = client.get(
        f"/api/v1/tournaments/{tournament_id}/teams",
        headers=users["org"],
    ).json()[0]
    fixtures = client.post(
        f"/api/v1/tournaments/{tournament_id}/fixtures",
        json={},
        headers=users["org"],
    )
    assert fixtures.status_code == 201, fixtures.text
    match = fixtures.json()[0]
    result_url = f"/api/v1/matches/{match['id']}/result"
    initial_score = client.post(
        result_url,
        json={"home_score": 1, "away_score": 0},
        headers=users["org"],
    )
    assert initial_score.status_code == 200, initial_score.text

    headers = users[username]
    assert client.patch(
        f"/api/v1/tournaments/{tournament_id}",
        json={"name": "Unauthorized update"},
        headers=headers,
    ).status_code == 403
    assert client.patch(
        f"/api/v1/tournaments/{tournament_id}/status",
        json={"status": "registration_open"},
        headers=headers,
    ).status_code == 403
    assert client.post(
        f"/api/v1/teams/{team['id']}/review",
        json={"decision": "rejected"},
        headers=headers,
    ).status_code == 403
    assert client.post(
        f"/api/v1/tournaments/{tournament_id}/fixtures",
        json={},
        headers=headers,
    ).status_code == 403
    assert client.patch(
        f"/api/v1/matches/{match['id']}",
        json={"scheduled_at": "2027-01-05 15:00"},
        headers=headers,
    ).status_code == 403
    assert client.post(
        result_url,
        json={"home_score": 2, "away_score": 0},
        headers=headers,
    ).status_code == 403


def test_assigned_scorer_and_score_override_are_independent(client, users):
    tournament_id = setup_org_fixtures(
        client,
        users,
        slug="org-score-access",
    )
    fixtures = client.post(
        f"/api/v1/tournaments/{tournament_id}/fixtures",
        json={},
        headers=users["org"],
    )
    assert fixtures.status_code == 201, fixtures.text
    match_id = fixtures.json()[0]["id"]
    with TestSession() as db:
        scorer_id = db.scalar(select(User.id).where(User.username == "scorer"))
        match = db.get(Match, match_id)
        match.scorer_id = scorer_id
        db.commit()

    result_url = f"/api/v1/matches/{match_id}/result"
    result = {"home_score": 1, "away_score": 0}
    for username in ("scorer2", "cap2", "cap3"):
        denied = client.post(result_url, json=result, headers=users[username])
        assert denied.status_code == 403

    assigned_result = client.post(result_url, json=result, headers=users["scorer"])
    assert assigned_result.status_code == 200, assigned_result.text

    scorer_correction = client.post(
        result_url,
        json={"home_score": 2, "away_score": 0},
        headers=users["scorer"],
    )
    manager_override = client.post(
        result_url,
        json={"home_score": 2, "away_score": 0},
        headers=users["cap2"],
    )
    owner_override = client.post(
        result_url,
        json={"home_score": 2, "away_score": 0},
        headers=users["org"],
    )
    assert scorer_correction.status_code == 403
    assert manager_override.status_code == 403
    assert owner_override.status_code == 200, owner_override.text


def test_org_registration_notifications_go_only_to_authorized_recipients(client, users):
    memberships = (
        ("org", OrganizationMemberRole.admin, OrganizationMemberStatus.active),
        ("cap1", OrganizationMemberRole.admin, OrganizationMemberStatus.active),
        ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
        ("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),
        ("cap4", OrganizationMemberRole.manager, OrganizationMemberStatus.invited),
        ("cap5", OrganizationMemberRole.admin, OrganizationMemberStatus.suspended),
    )
    tournament_id, _ = setup_open_registration(
        client,
        users,
        "registration-notifications",
        memberships,
    )
    team = register_team(client, users, tournament_id, "cap7", "Notification Team")
    update = client.put(
        f"/api/v1/teams/{team['id']}",
        json={"name": "Notification Team Updated", "players": players(3)},
        headers=users["cap7"],
    )
    assert update.status_code == 200, update.text

    for username in ("org", "cap1", "cap2"):
        types = [
            item["type"]
            for item in client.get("/api/v1/notifications", headers=users[username]).json()
        ]
        assert types.count("team_registered") == 1
        assert types.count("team_updated") == 1
    for username in ("cap3", "cap4", "cap5", "org2"):
        types = [
            item["type"]
            for item in client.get("/api/v1/notifications", headers=users[username]).json()
        ]
        assert "team_registered" not in types
        assert "team_updated" not in types


def test_individual_registration_notifications_go_to_current_owner(client, users):
    with TestSession() as db:
        creator = db.scalar(select(User).where(User.username == "org"))
        owner = db.scalar(select(User).where(User.username == "org2"))
        tournament = Tournament(
            name="Transferred Individual",
            sport="football",
            format=TournamentFormat.league,
            status=TournamentStatus.registration_open,
            organizer=creator,
            owner_user=owner,
        )
        db.add(tournament)
        db.commit()
        tournament_id = tournament.id

    register_team(client, users, tournament_id, "cap7", "Creator Notification")

    creator_notifications = client.get(
        "/api/v1/notifications",
        headers=users["org"],
    ).json()
    owner_notifications = client.get(
        "/api/v1/notifications",
        headers=users["org2"],
    ).json()
    assert creator_notifications == []
    assert [item["type"] for item in owner_notifications] == ["team_registered"]


def test_individual_registration_notification_is_not_duplicated_when_owner_is_creator(
    client, users
):
    tournament = create_tournament(client, users["org"], fmt="league")
    open_registration(client, users["org"], tournament["id"])

    register_team(client, users, tournament["id"], "cap7", "Owner Notification")

    owner_notifications = client.get(
        "/api/v1/notifications",
        headers=users["org"],
    ).json()
    assert [item["type"] for item in owner_notifications] == ["team_registered"]

