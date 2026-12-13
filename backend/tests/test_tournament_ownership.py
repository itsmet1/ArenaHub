from datetime import datetime, timezone

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    Organization,
    OrganizationStatus,
    Role,
    Tournament,
    TournamentFormat,
    TournamentStatus,
    User,
)
from conftest import TestSession


@pytest.fixture
def db_with_foreign_keys():
    db = TestSession()
    db.execute(text("PRAGMA foreign_keys=ON"))
    assert db.scalar(text("PRAGMA foreign_keys")) == 1
    try:
        yield db
    finally:
        db.rollback()
        db.execute(text("PRAGMA foreign_keys=OFF"))
        db.commit()
        db.close()


def create_user(db, username: str) -> User:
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


def create_tournament(
    db,
    organizer: User,
    owner_user: User | None = None,
    owner_organization: Organization | None = None,
) -> Tournament:
    tournament = Tournament(
        name="Ownership Cup",
        sport="football",
        format=TournamentFormat.league,
        organizer=organizer,
        owner_user=owner_user,
        owner_organization=owner_organization,
    )
    db.add(tournament)
    db.commit()
    return tournament


def raw_tournament_insert(
    organizer_id: int,
    owner_user_id: int | None,
    owner_organization_id: int | None,
):
    return insert(Tournament.__table__).values(
        name="Constraint Cup",
        sport="football",
        category="sports",
        format=TournamentFormat.league,
        status=TournamentStatus.draft,
        max_teams=8,
        min_squad=1,
        max_squad=20,
        points_win=3,
        points_draw=1,
        points_loss=0,
        organizer_id=organizer_id,
        owner_user_id=owner_user_id,
        owner_organization_id=owner_organization_id,
        created_at=datetime.now(timezone.utc),
    )


def test_individual_tournament_relationships_and_legacy_owner_default(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    owner = create_user(db, "owner")

    tournament = create_tournament(db, creator, owner_user=owner)
    assert tournament.organizer is creator
    assert tournament.owner_user is owner
    assert tournament.owner_organization is None
    assert tournament in creator.tournaments_created
    assert tournament in owner.tournaments_owned

    legacy_style_tournament = Tournament(
        name="Legacy API Cup",
        sport="football",
        format=TournamentFormat.knockout,
        organizer_id=creator.id,
    )
    db.add(legacy_style_tournament)
    db.commit()
    assert legacy_style_tournament.owner_user_id == creator.id
    assert legacy_style_tournament.owner_organization_id is None


def test_organization_tournament_relationships(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    organization_owner = create_user(db, "orgowner")
    organization = Organization(
        name="Campus Sports",
        slug="campus-sports",
        owner=organization_owner,
        status=OrganizationStatus.active,
    )
    db.add(organization)
    db.flush()

    tournament = create_tournament(db, creator, owner_organization=organization)
    assert tournament.organizer is creator
    assert tournament.owner_user is None
    assert tournament.owner_organization is organization
    assert tournament in organization.tournaments


def test_exactly_one_owner_check_rejects_both_or_neither(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    owner = create_user(db, "owner")
    organization_owner = create_user(db, "orgowner")
    organization = Organization(
        name="Campus Sports",
        slug="campus-sports",
        owner=organization_owner,
    )
    db.add(organization)
    db.commit()

    for owner_user_id, owner_organization_id in (
        (owner.id, organization.id),
        (None, None),
    ):
        with pytest.raises(IntegrityError):
            db.execute(
                raw_tournament_insert(
                    creator.id,
                    owner_user_id,
                    owner_organization_id,
                )
            )
            db.commit()
        db.rollback()


def test_owner_foreign_keys_reject_unknown_users_and_organizations(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    db.commit()

    for owner_user_id, owner_organization_id in ((99999, None), (None, 99999)):
        with pytest.raises(IntegrityError):
            db.execute(
                raw_tournament_insert(
                    creator.id,
                    owner_user_id,
                    owner_organization_id,
                )
            )
            db.commit()
        db.rollback()


def test_deleting_individual_owner_is_restricted(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    owner = create_user(db, "owner")
    create_tournament(db, creator, owner_user=owner)

    db.delete(owner)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.get(User, owner.id) is owner


def test_deleting_organization_owner_entity_is_restricted(db_with_foreign_keys):
    db = db_with_foreign_keys
    creator = create_user(db, "creator")
    organization_owner = create_user(db, "orgowner")
    organization = Organization(
        name="Campus Sports",
        slug="campus-sports",
        owner=organization_owner,
    )
    db.add(organization)
    db.flush()
    create_tournament(db, creator, owner_organization=organization)

    db.delete(organization)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.get(Organization, organization.id) is organization
