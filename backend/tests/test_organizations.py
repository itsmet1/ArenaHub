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
