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
