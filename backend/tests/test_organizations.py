import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.database import engine as application_engine
from app.models import (
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    User,
)
from conftest import TestSession

API = "/api/v1"


def enable_sqlite_foreign_keys(db):
    db.execute(text("PRAGMA foreign_keys=ON"))
    assert db.scalar(text("PRAGMA foreign_keys")) == 1


def disable_sqlite_foreign_keys(db):
    db.rollback()
    db.execute(text("PRAGMA foreign_keys=OFF"))
    db.commit()


def make_user(db, username: str) -> User:
    user = User(
        name=username,
        username=username,
        email=f"{username}@test.dev",
        password_hash="test-hash",
        role=Role.viewer,
    )
    db.add(user)
    db.flush()
    return user


def create_organization(client, headers, name="Campus Sports", **fields):
    return client.post(
        f"{API}/organizations",
        json={"name": name, **fields},
        headers=headers,
    )


def user_id(client, headers) -> int:
    response = client.get(f"{API}/auth/me", headers=headers)
    assert response.status_code == 200
    return response.json()["id"]


def add_membership(organization_id, member_id, role, member_status):
    with TestSession() as db:
        db.add(
            OrganizationMember(
                organization_id=organization_id,
                user_id=member_id,
                role=role,
                status=member_status,
            )
        )
        db.commit()


def invite_member(client, organization_id, headers, email, role="staff"):
    return client.post(
        f"{API}/organizations/{organization_id}/members",
        json={"email": email, "role": role},
        headers=headers,
    )


def test_organization_creation_links_owner():
    with TestSession() as db:
        owner = make_user(db, "owner")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
        )
        db.add(organization)
        db.commit()

        assert organization.owner.id == owner.id
        assert organization in owner.organizations_owned
        assert organization.description is None
        assert organization.logo_url is None


def test_user_can_own_multiple_organizations():
    with TestSession() as db:
        owner = make_user(db, "owner")
        organizations = [
            Organization(name=name, slug=slug, owner=owner, status=OrganizationStatus.active)
            for name, slug in (("Sports", "sports"), ("Esports", "esports"))
        ]
        db.add_all(organizations)
        db.commit()

        assert {organization.slug for organization in owner.organizations_owned} == {
            "sports",
            "esports",
        }


def test_organization_can_have_multiple_members():
    with TestSession() as db:
        owner = make_user(db, "owner")
        admin = make_user(db, "admin")
        staff = make_user(db, "staff")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
            memberships=[
                OrganizationMember(
                    user=admin,
                    role=OrganizationMemberRole.admin,
                    status=OrganizationMemberStatus.active,
                ),
                OrganizationMember(
                    user=staff,
                    invited_by=owner,
                    role=OrganizationMemberRole.staff,
                    status=OrganizationMemberStatus.invited,
                ),
            ],
        )
        db.add(organization)
        db.commit()

        assert {member.user.username for member in organization.memberships} == {"admin", "staff"}
        invitation = next(member for member in organization.memberships if member.user_id == staff.id)
        assert invitation.invited_by is owner
        assert invitation in owner.organization_invitations_sent


def test_user_can_have_different_roles_in_different_organizations():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        first = Organization(
            name="Sports",
            slug="sports",
            owner=owner,
            status=OrganizationStatus.active,
        )
        second = Organization(
            name="Esports",
            slug="esports",
            owner=owner,
            status=OrganizationStatus.active,
        )
        db.add_all([first, second])
        db.flush()
        db.add_all(
            [
                OrganizationMember(
                    organization=first,
                    user=member,
                    role=OrganizationMemberRole.admin,
                    status=OrganizationMemberStatus.active,
                ),
                OrganizationMember(
                    organization=second,
                    user=member,
                    role=OrganizationMemberRole.manager,
                    status=OrganizationMemberStatus.active,
                ),
            ]
        )
        db.commit()

        memberships = db.scalars(
            select(OrganizationMember).where(OrganizationMember.user_id == member.id)
        ).all()
        assert {membership.role for membership in memberships} == {
            OrganizationMemberRole.admin,
            OrganizationMemberRole.manager,
        }
        assert member.role == Role.viewer


def test_duplicate_organization_membership_is_rejected():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
        )
        db.add(organization)
        db.flush()
        membership_fields = {
            "organization_id": organization.id,
            "user_id": member.id,
            "role": OrganizationMemberRole.staff,
            "status": OrganizationMemberStatus.active,
        }
        db.add_all([OrganizationMember(**membership_fields), OrganizationMember(**membership_fields)])

        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_organization_deletion_cascades_to_memberships():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
            memberships=[
                OrganizationMember(
                    user=member,
                    role=OrganizationMemberRole.staff,
                    status=OrganizationMemberStatus.active,
                )
            ],
        )
        db.add(organization)
        db.commit()
        membership_id = organization.memberships[0].id

        db.delete(organization)
        db.commit()

        assert db.get(OrganizationMember, membership_id) is None


def test_organization_slug_is_unique():
    with TestSession() as db:
        owner = make_user(db, "owner")
        db.add_all(
            [
                Organization(
                    name="Campus Sports",
                    slug="campus-sports",
                    owner=owner,
                    status=OrganizationStatus.active,
                ),
                Organization(
                    name="Other Sports",
                    slug="campus-sports",
                    owner=owner,
                    status=OrganizationStatus.active,
                ),
            ]
        )

        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_organization_and_membership_defaults():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
        )
        organization.memberships.append(OrganizationMember(user=member))
        db.add(organization)
        db.commit()

        assert organization.status == OrganizationStatus.active
        assert organization.memberships[0].role == OrganizationMemberRole.staff
        assert organization.memberships[0].status == OrganizationMemberStatus.invited


def test_sqlite_application_engine_enables_foreign_keys():
    with application_engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1


def test_organization_delete_cascades_in_database_with_sqlite_foreign_keys():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
            memberships=[
                OrganizationMember(
                    user=member,
                    role=OrganizationMemberRole.staff,
                    status=OrganizationMemberStatus.active,
                )
            ],
        )
        db.add(organization)
        db.commit()
        organization_id = organization.id

        enable_sqlite_foreign_keys(db)
        try:
            db.execute(
                text("DELETE FROM organizations WHERE id = :organization_id"),
                {"organization_id": organization_id},
            )
            db.commit()

            count = db.scalar(
                text(
                    "SELECT COUNT(*) FROM organization_members "
                    "WHERE organization_id = :organization_id"
                ),
                {"organization_id": organization_id},
            )
            assert count == 0
        finally:
            disable_sqlite_foreign_keys(db)


def test_user_deletion_is_restricted_for_owner_member_and_inviter():
    with TestSession() as db:
        owner = make_user(db, "owner")
        member = make_user(db, "member")
        inviter = make_user(db, "inviter")
        organization = Organization(
            name="Campus Sports",
            slug="campus-sports",
            owner=owner,
            status=OrganizationStatus.active,
            memberships=[
                OrganizationMember(
                    user=member,
                    invited_by=inviter,
                    role=OrganizationMemberRole.staff,
                    status=OrganizationMemberStatus.invited,
                )
            ],
        )
        db.add(organization)
        db.commit()
        user_ids = (owner.id, member.id, inviter.id)

        enable_sqlite_foreign_keys(db)
        try:
            for user_id in user_ids:
                db.delete(db.get(User, user_id))
                with pytest.raises(IntegrityError):
                    db.commit()
                db.rollback()

            membership = db.scalar(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == organization.id,
                    OrganizationMember.user_id == member.id,
                )
            )
            assert membership is not None
            assert membership.invited_by_user_id == inviter.id
        finally:
            disable_sqlite_foreign_keys(db)


def test_authenticated_user_can_create_organization(client, users):
    response = create_organization(
        client,
        users["viewer"],
        description="A local sports organization",
        logo_url="https://example.test/logo.png",
    )

    assert response.status_code == 201
    assert response.json()["owner_user_id"] == user_id(client, users["viewer"])
    assert response.json()["slug"] == "campus-sports"
    assert response.json()["status"] == "active"
    assert "password_hash" not in response.json()


def test_organization_endpoints_require_authentication(client):
    assert create_organization(client, None).status_code == 401
    assert client.get(f"{API}/organizations").status_code == 401
    assert client.get(f"{API}/organizations/1").status_code == 401


def test_list_organizations_includes_only_owned_and_active_memberships(client, users):
    viewer_id = user_id(client, users["viewer"])
    own = create_organization(client, users["viewer"], "Own Organization").json()
    active = create_organization(client, users["org"], "Active Member Org").json()
    invited = create_organization(client, users["org2"], "Invited Member Org").json()
    suspended = create_organization(client, users["scorer"], "Suspended Member Org").json()

    add_membership(
        own["id"],
        viewer_id,
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.active,
    )
    add_membership(
        active["id"],
        viewer_id,
        OrganizationMemberRole.manager,
        OrganizationMemberStatus.active,
    )
    add_membership(
        invited["id"],
        viewer_id,
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.invited,
    )
    add_membership(
        suspended["id"],
        viewer_id,
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.suspended,
    )

    response = client.get(f"{API}/organizations", headers=users["viewer"])
    assert response.status_code == 200
    ids = [organization["id"] for organization in response.json()]
    assert ids.count(own["id"]) == 1
    assert active["id"] in ids
    assert invited["id"] not in ids
    assert suspended["id"] not in ids


def test_organization_detail_allows_owner_active_member_and_platform_admin(client, users):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.active,
    )

    for who in ("org", "cap1", "admin"):
        response = client.get(
            f"{API}/organizations/{organization['id']}",
            headers=users[who],
        )
        assert response.status_code == 200

    assert client.get(f"{API}/organizations/99999", headers=users["viewer"]).status_code == 404
    assert client.get(
        f"{API}/organizations/{organization['id']}",
        headers=users["viewer"],
    ).status_code == 404


@pytest.mark.parametrize(
    "member_status",
    [OrganizationMemberStatus.invited, OrganizationMemberStatus.suspended],
)
def test_organization_detail_rejects_non_active_members(client, users, member_status):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        member_status,
    )

    response = client.get(
        f"{API}/organizations/{organization['id']}",
        headers=users["cap1"],
    )
    assert response.status_code == 404


def test_suspended_organization_is_hidden_from_normal_access(client, users):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )
    with TestSession() as db:
        stored = db.get(Organization, organization["id"])
        stored.status = OrganizationStatus.suspended
        db.commit()

    for who in ("org", "cap1"):
        assert client.get(
            f"{API}/organizations/{organization['id']}",
            headers=users[who],
        ).status_code == 404
    assert client.get(
        f"{API}/organizations/{organization['id']}",
        headers=users["admin"],
    ).status_code == 200
    assert all(
        item["id"] != organization["id"]
        for item in client.get(f"{API}/organizations", headers=users["org"]).json()
    )


def test_only_owner_and_active_organization_admin_can_update(client, users):
    organization = create_organization(client, users["org"]).json()
    for user, role in (
        ("cap1", OrganizationMemberRole.admin),
        ("cap2", OrganizationMemberRole.manager),
        ("cap3", OrganizationMemberRole.staff),
    ):
        add_membership(
            organization["id"],
            user_id(client, users[user]),
            role,
            OrganizationMemberStatus.active,
        )

    assert client.patch(
        f"{API}/organizations/{organization['id']}",
        json={"description": "Updated by owner"},
        headers=users["org"],
    ).status_code == 200
    assert client.patch(
        f"{API}/organizations/{organization['id']}",
        json={"name": "Admin update"},
        headers=users["cap1"],
    ).status_code == 200
    for who in ("cap2", "cap3", "admin"):
        assert client.patch(
            f"{API}/organizations/{organization['id']}",
            json={"name": "Not allowed"},
            headers=users[who],
        ).status_code == 403


def test_slug_uniqueness_and_update_validation(client, users):
    first = create_organization(client, users["org"], "Same Name").json()
    second = create_organization(client, users["org2"], "Same Name").json()
    assert first["slug"] == "same-name"
    assert second["slug"] == "same-name-2"

    duplicate = create_organization(client, users["cap1"], "Custom", slug=first["slug"])
    assert duplicate.status_code == 409
    invalid = create_organization(client, users["cap1"], "Invalid", slug="Bad Slug!")
    assert invalid.status_code == 422

    conflict = client.patch(
        f"{API}/organizations/{second['id']}",
        json={"slug": first["slug"]},
        headers=users["org2"],
    )
    assert conflict.status_code == 409
    updated = client.patch(
        f"{API}/organizations/{second['id']}",
        json={"slug": "a-new-slug"},
        headers=users["org2"],
    )
    assert updated.status_code == 200
    assert updated.json()["slug"] == "a-new-slug"

    assert client.patch(
        f"{API}/organizations/{second['id']}",
        json={"owner_user_id": user_id(client, users["viewer"])},
        headers=users["org2"],
    ).status_code == 422
    assert client.patch(
        f"{API}/organizations/{second['id']}",
        json={"status": "suspended"},
        headers=users["org2"],
    ).status_code == 422


def test_deletion_is_owner_only_and_cascades_memberships(client, users):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )

    for who in ("cap1", "admin"):
        assert client.delete(
            f"{API}/organizations/{organization['id']}",
            headers=users[who],
        ).status_code == 403
    assert client.delete(
        f"{API}/organizations/{organization['id']}",
        headers=users["org"],
    ).status_code == 204
    assert client.get(
        f"{API}/organizations/{organization['id']}",
        headers=users["admin"],
    ).status_code == 404


def test_delete_returns_conflict_when_dependent_records_restrict_deletion(client, users):
    organization = create_organization(client, users["org"]).json()
    with TestSession() as db:
        enable_sqlite_foreign_keys(db)
        db.execute(
            text(
                "CREATE TABLE organization_deletion_blockers ("
                "id INTEGER PRIMARY KEY, "
                "organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT)"
            )
        )
        db.execute(
            text(
                "INSERT INTO organization_deletion_blockers (organization_id) "
                "VALUES (:organization_id)"
            ),
            {"organization_id": organization["id"]},
        )
        db.commit()

    try:
        response = client.delete(
            f"{API}/organizations/{organization['id']}",
            headers=users["org"],
        )
        assert response.status_code == 409
        assert client.get(
            f"{API}/organizations/{organization['id']}",
            headers=users["org"],
        ).status_code == 200
    finally:
        with TestSession() as db:
            db.execute(text("DROP TABLE organization_deletion_blockers"))
            db.commit()
            disable_sqlite_foreign_keys(db)


def test_member_management_endpoints_require_authentication(client, users):
    organization = create_organization(client, users["org"]).json()
    invited = invite_member(
        client,
        organization["id"],
        users["org"],
        "cap1@t.dev",
    ).json()

    requests = (
        ("get", f"{API}/organizations/{organization['id']}/members", None),
        ("post", f"{API}/organizations/{organization['id']}/members", {"email": "cap2@t.dev", "role": "staff"}),
        ("get", f"{API}/organizations/invitations", None),
        ("post", f"{API}/organizations/invitations/{invited['id']}/accept", None),
        ("post", f"{API}/organizations/invitations/{invited['id']}/reject", None),
        ("patch", f"{API}/organizations/{organization['id']}/members/{invited['user_id']}", {"role": "manager"}),
        ("delete", f"{API}/organizations/{organization['id']}/members/{invited['user_id']}", None),
    )
    for method, url, body in requests:
        response = getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)
        assert response.status_code == 401


def test_owner_active_admin_and_manager_can_list_members_but_staff_cannot(client, users):
    organization = create_organization(client, users["org"]).json()
    for number, role in (
        (1, OrganizationMemberRole.admin),
        (2, OrganizationMemberRole.manager),
        (3, OrganizationMemberRole.staff),
    ):
        add_membership(
            organization["id"],
            user_id(client, users[f"cap{number}"]),
            role,
            OrganizationMemberStatus.active,
        )

    for who in ("org", "cap1", "cap2"):
        response = client.get(
            f"{API}/organizations/{organization['id']}/members",
            headers=users[who],
        )
        assert response.status_code == 200
        assert len(response.json()) == 3
        assert all("password_hash" not in item for item in response.json())
    assert client.get(
        f"{API}/organizations/{organization['id']}/members",
        headers=users["cap3"],
    ).status_code == 403
    assert client.get(
        f"{API}/organizations/{organization['id']}/members",
        headers=users["admin"],
    ).status_code == 403


def test_owner_and_active_admin_can_invite_but_manager_and_staff_cannot(client, users):
    organization = create_organization(client, users["org"]).json()
    for number, role in (
        (1, OrganizationMemberRole.admin),
        (2, OrganizationMemberRole.manager),
        (3, OrganizationMemberRole.staff),
    ):
        add_membership(
            organization["id"],
            user_id(client, users[f"cap{number}"]),
            role,
            OrganizationMemberStatus.active,
        )

    owner_invite = invite_member(client, organization["id"], users["org"], "viewer@t.dev")
    assert owner_invite.status_code == 201
    assert owner_invite.json()["status"] == "invited"
    assert owner_invite.json()["role"] == "staff"
    assert owner_invite.json()["joined_at"] is None
    assert owner_invite.json()["email"] == "viewer@t.dev"

    admin_invite = invite_member(client, organization["id"], users["cap1"], "scorer@t.dev", "manager")
    assert admin_invite.status_code == 201
    assert admin_invite.json()["role"] == "manager"
    assert admin_invite.json()["status"] == "invited"

    for who in ("cap2", "cap3", "admin"):
        response = invite_member(
            client,
            organization["id"],
            users[who],
            "scorer2@t.dev",
        )
        assert response.status_code == 403

    assert client.get(f"{API}/auth/me", headers=users["viewer"]).json()["role"] == "viewer"
    assert client.get(f"{API}/auth/me", headers=users["scorer"]).json()["role"] == "scorer"


@pytest.mark.parametrize(
    ("inviter", "role", "invitee"),
    [
        ("org", "admin", "cap4"),
        ("org", "manager", "cap5"),
        ("org", "staff", "cap6"),
        ("cap1", "admin", "cap4"),
        ("cap1", "manager", "cap5"),
        ("cap1", "staff", "cap6"),
    ],
)
def test_owners_and_active_admins_can_invite_each_role(client, users, inviter, role, invitee):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )

    response = invite_member(
        client,
        organization["id"],
        users[inviter],
        f"{invitee}@t.dev",
        role,
    )

    assert response.status_code == 201, response.text
    assert response.json()["role"] == role
    assert response.json()["status"] == "invited"
    assert response.json()["joined_at"] is None


def test_admin_invitation_grants_no_access_before_acceptance(client, users):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )
    invitation = invite_member(
        client,
        organization["id"],
        users["cap1"],
        "cap4@t.dev",
        "admin",
    ).json()

    assert invitation["status"] == "invited"
    assert client.patch(
        f"{API}/organizations/{organization['id']}",
        json={"description": "Should not be editable yet"},
        headers=users["cap4"],
    ).status_code == 403
    assert invite_member(
        client,
        organization["id"],
        users["cap4"],
        "cap5@t.dev",
        "staff",
    ).status_code == 403

    accepted = client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap4"],
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "active"
    assert client.patch(
        f"{API}/organizations/{organization['id']}",
        json={"description": "Now active"},
        headers=users["cap4"],
    ).status_code == 200


def test_invitation_status_cannot_be_supplied_by_client(client, users):
    organization = create_organization(client, users["org"]).json()
    response = client.post(
        f"{API}/organizations/{organization['id']}/members",
        json={"email": "cap4@t.dev", "role": "admin", "status": "active"},
        headers=users["org"],
    )

    assert response.status_code == 422


def test_inactive_admin_memberships_do_not_grant_member_management(client, users):
    organization = create_organization(client, users["org"]).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap1"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.invited,
    )
    add_membership(
        organization["id"],
        user_id(client, users["cap2"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.suspended,
    )

    for who in ("cap1", "cap2"):
        assert client.get(
            f"{API}/organizations/{organization['id']}/members",
            headers=users[who],
        ).status_code == 403
        assert invite_member(
            client,
            organization["id"],
            users[who],
            "scorer2@t.dev",
        ).status_code == 403


def test_invitation_rejects_unknown_owner_and_duplicate_users(client, users):
    organization = create_organization(client, users["org"]).json()
    assert invite_member(
        client,
        organization["id"],
        users["org"],
        "missing@t.dev",
    ).status_code == 404
    assert invite_member(
        client,
        organization["id"],
        users["org"],
        "org@t.dev",
    ).status_code == 400

    first = invite_member(client, organization["id"], users["org"], "cap1@t.dev")
    assert first.status_code == 201
    assert invite_member(
        client,
        organization["id"],
        users["org"],
        "cap1@t.dev",
        "manager",
    ).status_code == 409


def test_current_user_sees_only_their_pending_invitations(client, users):
    organization = create_organization(client, users["org"]).json()
    invite_member(client, organization["id"], users["org"], "cap1@t.dev", "admin")
    invite_member(client, organization["id"], users["org"], "cap2@t.dev", "manager")

    response = client.get(f"{API}/organizations/invitations", headers=users["cap1"])
    assert response.status_code == 200
    assert len(response.json()) == 1
    invitation = response.json()[0]
    assert invitation["organization_id"] == organization["id"]
    assert invitation["organization_name"] == organization["name"]
    assert invitation["role"] == "admin"
    assert invitation["inviter"]["id"] == user_id(client, users["org"])
    assert invitation["created_at"]
    assert client.get(f"{API}/organizations/invitations", headers=users["cap2"]).json()[0]["role"] == "manager"
    assert client.get(f"{API}/organizations/invitations", headers=users["viewer"]).json() == []


def test_invitation_acceptance_is_recipient_only_and_one_time(client, users):
    organization = create_organization(client, users["org"]).json()
    invitation = invite_member(
        client,
        organization["id"],
        users["org"],
        "cap1@t.dev",
        "manager",
    ).json()

    assert client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap2"],
    ).status_code == 404
    accepted = client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap1"],
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "active"
    assert accepted.json()["role"] == "manager"
    assert accepted.json()["joined_at"]
    assert client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap1"],
    ).status_code == 409


def test_invitation_rejection_is_recipient_only_and_removes_pending_membership(client, users):
    organization = create_organization(client, users["org"]).json()
    invitation = invite_member(
        client,
        organization["id"],
        users["org"],
        "cap1@t.dev",
    ).json()
    invitation_url = f"{API}/organizations/invitations/{invitation['id']}/reject"

    assert client.post(invitation_url, headers=users["cap2"]).status_code == 404
    assert client.post(invitation_url, headers=users["cap1"]).status_code == 204
    assert client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap1"],
    ).status_code == 404
    assert client.get(f"{API}/organizations/invitations", headers=users["cap1"]).json() == []


def test_owner_alone_can_update_active_member_roles(client, users):
    organization = create_organization(client, users["org"]).json()
    member_id = user_id(client, users["cap1"])
    add_membership(
        organization["id"],
        member_id,
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.active,
    )
    add_membership(
        organization["id"],
        user_id(client, users["cap2"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )

    url = f"{API}/organizations/{organization['id']}/members/{member_id}"
    assert client.patch(url, json={"role": "manager"}, headers=users["cap2"]).status_code == 403
    updated = client.patch(url, json={"role": "admin"}, headers=users["org"])
    assert updated.status_code == 200
    assert updated.json()["role"] == "admin"
    assert client.get(f"{API}/auth/me", headers=users["cap1"]).json()["role"] == "captain"


def test_role_update_rejects_owner_nonactive_and_wrong_organization_members(client, users):
    organization = create_organization(client, users["org"]).json()
    other_organization = create_organization(client, users["org2"]).json()
    owner_id = user_id(client, users["org"])
    invited_id = user_id(client, users["cap1"])
    add_membership(
        organization["id"],
        invited_id,
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.invited,
    )

    owner_url = f"{API}/organizations/{organization['id']}/members/{owner_id}"
    assert client.patch(
        owner_url,
        json={"role": "staff"},
        headers=users["org"],
    ).status_code == 400
    invited_url = f"{API}/organizations/{organization['id']}/members/{invited_id}"
    assert client.patch(
        invited_url,
        json={"role": "manager"},
        headers=users["org"],
    ).status_code == 409
    wrong_org_url = f"{API}/organizations/{other_organization['id']}/members/{invited_id}"
    assert client.patch(
        wrong_org_url,
        json={"role": "manager"},
        headers=users["org2"],
    ).status_code == 404
    assert client.patch(
        f"{API}/organizations/{organization['id']}/members/{invited_id}",
        json={"role": "owner"},
        headers=users["org"],
    ).status_code == 422


def test_owner_and_admin_can_remove_members_but_admin_cannot_remove_admin(client, users):
    organization = create_organization(client, users["org"]).json()
    staff_id = user_id(client, users["cap1"])
    admin_id = user_id(client, users["cap2"])
    another_admin_id = user_id(client, users["cap3"])
    add_membership(
        organization["id"],
        staff_id,
        OrganizationMemberRole.staff,
        OrganizationMemberStatus.active,
    )
    add_membership(
        organization["id"],
        admin_id,
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )
    add_membership(
        organization["id"],
        another_admin_id,
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )

    staff_url = f"{API}/organizations/{organization['id']}/members/{staff_id}"
    assert client.delete(staff_url, headers=users["cap2"]).status_code == 204
    assert client.delete(staff_url, headers=users["org"]).status_code == 404
    another_admin_url = f"{API}/organizations/{organization['id']}/members/{another_admin_id}"
    assert client.delete(another_admin_url, headers=users["cap2"]).status_code == 403
    own_admin_url = f"{API}/organizations/{organization['id']}/members/{admin_id}"
    assert client.delete(own_admin_url, headers=users["cap2"]).status_code == 204
    assert client.delete(another_admin_url, headers=users["org"]).status_code == 204


def test_member_removal_rejects_owner_unknown_member_and_non_admin_actor(client, users):
    organization = create_organization(client, users["org"]).json()
    manager_id = user_id(client, users["cap1"])
    add_membership(
        organization["id"],
        manager_id,
        OrganizationMemberRole.manager,
        OrganizationMemberStatus.active,
    )

    owner_url = f"{API}/organizations/{organization['id']}/members/{user_id(client, users['org'])}"
    assert client.delete(owner_url, headers=users["org"]).status_code == 400
    assert client.delete(
        f"{API}/organizations/{organization['id']}/members/99999",
        headers=users["org"],
    ).status_code == 404
    assert client.delete(
        f"{API}/organizations/{organization['id']}/members/{manager_id}",
        headers=users["cap1"],
    ).status_code == 403


def test_suspended_organizations_reject_member_management_and_invitation_actions(client, users):
    organization = create_organization(client, users["org"]).json()
    invitation = invite_member(
        client,
        organization["id"],
        users["org"],
        "cap1@t.dev",
    ).json()
    add_membership(
        organization["id"],
        user_id(client, users["cap2"]),
        OrganizationMemberRole.admin,
        OrganizationMemberStatus.active,
    )
    with TestSession() as db:
        stored = db.get(Organization, organization["id"])
        stored.status = OrganizationStatus.suspended
        db.commit()

    assert client.get(
        f"{API}/organizations/{organization['id']}/members",
        headers=users["org"],
    ).status_code == 404
    assert invite_member(
        client,
        organization["id"],
        users["org"],
        "cap3@t.dev",
    ).status_code == 404
    assert client.patch(
        f"{API}/organizations/{organization['id']}/members/{user_id(client, users['cap2'])}",
        json={"role": "manager"},
        headers=users["org"],
    ).status_code == 404
    assert client.delete(
        f"{API}/organizations/{organization['id']}/members/{user_id(client, users['cap2'])}",
        headers=users["org"],
    ).status_code == 404
    assert client.post(
        f"{API}/organizations/invitations/{invitation['id']}/accept",
        headers=users["cap1"],
    ).status_code == 404
    assert client.post(
        f"{API}/organizations/invitations/{invitation['id']}/reject",
        headers=users["cap1"],
    ).status_code == 404
