"""Migrations are the only source of the schema: the seed must leave a database the API accepts.

PostgreSQL tests run when ARENAHUB_TEST_POSTGRES_URL points at a throwaway database, e.g.
ARENAHUB_TEST_POSTGRES_URL=postgresql+psycopg://postgres@127.0.0.1:5432/arenahub_test
(its ArenaHub tables are dropped and recreated).
"""
import os

import pytest
from alembic import command
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app import seed
from app.main import check_database_revision
from app.migrations import alembic_config, reset_schema
from app.models import Channel, Tournament, User

PG_URL = os.environ.get("ARENAHUB_TEST_POSTGRES_URL")


def sqlite_engine(tmp_path):
    return create_engine(f"sqlite:///{tmp_path / 'arenahub.db'}")


def pg_engine():
    if not PG_URL:
        pytest.skip("set ARENAHUB_TEST_POSTGRES_URL to run PostgreSQL migration tests")
    return create_engine(PG_URL)


def run_migration(engine, action, revision):
    cfg = alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        getattr(command, action)(cfg, revision)


def set_sqlite_foreign_keys(engine, enabled):
    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            setting = "ON" if enabled else "OFF"
            connection.exec_driver_sql(f"PRAGMA foreign_keys={setting}")
            connection.commit()


def insert_legacy_tournament_data(engine):
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, name, username, email, password_hash, role, is_active, created_at) "
                "VALUES "
                "(1, 'Creator', 'creator', 'creator@test.dev', 'x', 'organizer', true, CURRENT_TIMESTAMP), "
                "(2, 'Captain', 'captain', 'captain@test.dev', 'x', 'captain', true, CURRENT_TIMESTAMP), "
                "(3, 'Org Owner', 'orgowner', 'orgowner@test.dev', 'x', 'viewer', true, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO organizations "
                "(id, name, slug, owner_user_id, status, created_at) "
                "VALUES (1, 'Campus Sports', 'campus-sports', 3, 'active', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO tournaments "
                "(id, name, sport, category, format, status, max_teams, min_squad, max_squad, "
                "points_win, points_draw, points_loss, organizer_id, champion_team_id, created_at) "
                "VALUES (1, 'Legacy Cup', 'football', 'sports', 'league', 'completed', "
                "8, 1, 20, 3, 1, 0, 1, NULL, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO teams "
                "(id, tournament_id, source_team_id, name, captain_id, status, review_note, created_at) "
                "VALUES "
                "(1, 1, NULL, 'Lions', 2, 'approved', NULL, CURRENT_TIMESTAMP), "
                "(2, 1, NULL, 'Tigers', 2, 'approved', NULL, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO players (id, team_id, user_id, name, member_status) "
                "VALUES (1, 1, 2, 'Captain', 'accepted')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO matches "
                "(id, tournament_id, round, round_name, position, home_team_id, away_team_id, "
                "home_score, away_score, winner_team_id, status, is_bye, scheduled_at, venue, "
                "scorer_id, next_match_id, next_slot) "
                "VALUES (1, 1, 1, 'Final', 0, 1, 2, 2, 1, 1, 'completed', false, "
                "'2026-12-13 12:00', 'Main Field', NULL, NULL, NULL)"
            )
        )
        connection.execute(
            text("UPDATE tournaments SET champion_team_id = 1 WHERE id = 1")
        )


# Demo data: 17 users (incl. Demo Captain and Demo Player), 3 tournaments, 1 streaming channel.
def counts(engine):
    with engine.connect() as c:
        return tuple(c.scalar(select(func.count()).select_from(m)) for m in (User, Tournament, Channel))


@pytest.fixture(params=["sqlite", "postgresql"])
def engine(request, tmp_path):
    eng = sqlite_engine(tmp_path) if request.param == "sqlite" else pg_engine()
    yield eng
    eng.dispose()


def test_seed_on_empty_database_is_accepted_at_startup(engine):
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (17, 3, 1)


def test_seed_repairs_database_built_without_migrations(engine):
    """Databases created by the old seed (create_all, no alembic_version) — like existing dev DBs."""
    reset_schema(engine)
    with engine.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))
    with pytest.raises(RuntimeError, match="revision mismatch"):
        check_database_revision(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (17, 3, 1)


def test_seed_is_repeatable(engine):
    seed.run(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (17, 3, 1)


def test_downgrade_then_upgrade_round_trips(engine):
    reset_schema(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "base")
        if engine.dialect.name == "postgresql":  # enum types must not survive the downgrade
            assert c.scalar(text("select count(*) from pg_type where typtype = 'e'")) == 0
        command.upgrade(cfg, "head")
    check_database_revision(engine)


def test_0002_backfills_usernames_for_existing_users(engine):
    """Upgrading a populated 0001 database gives every user a valid, unique username."""
    reset_schema(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0001_baseline")
        for i, email in enumerate(["cs@uiu.ac.bd", "CS@other.org", "rahim+test@x.com", "ok.name@x.com"], 1):
            c.execute(text("INSERT INTO users (id, name, email, password_hash, role, is_active, created_at) "
                           "VALUES (:i, 'U', :e, 'x', 'viewer', true, CURRENT_TIMESTAMP)"), {"i": i, "e": email})
        c.execute(text("INSERT INTO tournaments (id, name, sport, category, format, status, max_teams, min_squad, "
                       "max_squad, points_win, points_draw, points_loss, organizer_id, created_at) VALUES "
                       "(1, 'Cup', 'football', 'sports', 'league', 'draft', 8, 1, 10, 3, 1, 0, 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO teams (id, tournament_id, name, captain_id, status, created_at) "
                       "VALUES (1, 1, 'T', 1, 'pending', CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO players (id, team_id, name) VALUES (1, 1, 'Old Player')"))
        command.upgrade(cfg, "head")
    check_database_revision(engine)
    with engine.connect() as c:
        names = [r[0] for r in c.execute(text("SELECT username FROM users ORDER BY id"))]
        assert names == ["cs_user", "CS_user2", "rahimtest", "ok.name"]
        assert c.scalar(text("SELECT member_status FROM players WHERE id = 1")) == "accepted"


def test_seed_usernames_follow_signup_rules(engine):
    seed.run(engine)
    with engine.connect() as c:
        names = [r[0] for r in c.execute(text("SELECT username FROM users"))]
    assert len(names) == len({n.lower() for n in names})
    assert all(3 <= len(n) <= 30 for n in names), names


def test_revision_ids_fit_alembic_version_column():
    """alembic_version.version_num is VARCHAR(32). SQLite ignores the limit; PostgreSQL doesn't."""
    from alembic.script import ScriptDirectory

    ids = [rev.revision for rev in ScriptDirectory.from_config(alembic_config()).walk_revisions()]
    assert ids and all(len(i) <= 32 for i in ids), [i for i in ids if len(i) > 32]


def test_player_role_round_trips(engine):
    """0003 adds the "player" role (a native ENUM value on PostgreSQL); downgrading makes players viewers."""
    reset_schema(engine)
    insert = text("INSERT INTO users (name, username, email, password_hash, role, is_active, created_at) "
                  "VALUES ('P', 'pl', 'p@x.com', 'x', 'player', true, CURRENT_TIMESTAMP)")
    with engine.begin() as c:
        c.execute(insert)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0002_usernames_teams")
        assert c.scalar(text("SELECT role FROM users WHERE username = 'pl'")) == "viewer"
    engine.dispose()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        c.execute(text("UPDATE users SET role = 'player' WHERE username = 'pl'"))
    check_database_revision(engine)


def test_0005_backfills_ownership_and_preserves_existing_tournament_data(engine):
    reset_schema(engine)
    run_migration(engine, "downgrade", "0004_organizations")
    insert_legacy_tournament_data(engine)
    set_sqlite_foreign_keys(engine, True)

    run_migration(engine, "upgrade", "head")

    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1
        indexes = {index["name"] for index in inspect(connection).get_indexes("tournaments")}
        assert "ix_tournaments_owner_user_id" in indexes
        assert "ix_tournaments_owner_organization_id" in indexes
        foreign_keys = inspect(connection).get_foreign_keys("tournaments")
        owner_user_fk = next(
            foreign_key
            for foreign_key in foreign_keys
            if foreign_key["constrained_columns"] == ["owner_user_id"]
        )
        owner_organization_fk = next(
            foreign_key
            for foreign_key in foreign_keys
            if foreign_key["constrained_columns"] == ["owner_organization_id"]
        )
        assert owner_user_fk["options"]["ondelete"] == "RESTRICT"
        assert owner_organization_fk["options"]["ondelete"] == "RESTRICT"
        tournament = connection.execute(
            text(
                "SELECT organizer_id, owner_user_id, owner_organization_id, champion_team_id "
                "FROM tournaments WHERE id = 1"
            )
        ).one()
        assert tuple(tournament) == (1, 1, None, 1)
        assert connection.execute(
            text("SELECT name, status FROM teams WHERE id = 1")
        ).one() == ("Lions", "approved")
        assert connection.execute(
            text("SELECT home_score, away_score, winner_team_id FROM matches WHERE id = 1")
        ).one() == (2, 1, 1)
        assert connection.execute(
            text("SELECT name, member_status FROM players WHERE id = 1")
        ).one() == ("Captain", "accepted")

    organization_tournament = text(
        "INSERT INTO tournaments "
        "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
        "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
        "owner_organization_id, created_at) "
        "VALUES ('Org Cup', 'football', 'sports', 'league', 'draft', 8, 1, 20, "
        "3, 1, 0, 1, NULL, 1, CURRENT_TIMESTAMP)"
    )
    with engine.begin() as connection:
        connection.execute(organization_tournament)
    for owner_user_id, owner_organization_id in ((99999, None), (None, 99999)):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO tournaments "
                        "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
                        "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                        "owner_organization_id, created_at) "
                        "VALUES ('Invalid FK Cup', 'football', 'sports', 'league', 'draft', "
                        "8, 1, 20, 3, 1, 0, 1, :owner_user_id, :owner_organization_id, CURRENT_TIMESTAMP)"
                    ),
                    {
                        "owner_user_id": owner_user_id,
                        "owner_organization_id": owner_organization_id,
                    },
                )
    for owner_user_id, owner_organization_id in ((1, 1), (None, None)):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO tournaments "
                        "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
                        "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                        "owner_organization_id, created_at) "
                        "VALUES ('Invalid Cup', 'football', 'sports', 'league', 'draft', "
                        "8, 1, 20, 3, 1, 0, 1, :owner_user_id, :owner_organization_id, CURRENT_TIMESTAMP)"
                    ),
                    {
                        "owner_user_id": owner_user_id,
                        "owner_organization_id": owner_organization_id,
                    },
                )


def test_0005_downgrade_refuses_organization_owned_tournaments(engine):
    reset_schema(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, name, username, email, password_hash, role, is_active, created_at) "
                "VALUES (1, 'Creator', 'creator', 'creator@test.dev', 'x', 'organizer', true, CURRENT_TIMESTAMP), "
                "(2, 'Org Owner', 'orgowner', 'orgowner@test.dev', 'x', 'viewer', true, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO organizations "
                "(id, name, slug, owner_user_id, status, created_at) "
                "VALUES (1, 'Campus Sports', 'campus-sports', 2, 'active', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO tournaments "
                "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
                "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                "owner_organization_id, created_at) "
                "VALUES ('Org Cup', 'football', 'sports', 'league', 'draft', 8, 1, 20, "
                "3, 1, 0, 1, NULL, 1, CURRENT_TIMESTAMP)"
            )
        )

    with pytest.raises(RuntimeError, match="organization-owned tournaments exist"):
        run_migration(engine, "downgrade", "0004_organizations")
    check_database_revision(engine)


def test_0005_downgrade_refuses_individual_owner_different_from_creator(engine):
    reset_schema(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, name, username, email, password_hash, role, is_active, created_at) "
                "VALUES "
                "(1, 'Creator', 'creator', 'creator@test.dev', 'x', 'organizer', true, CURRENT_TIMESTAMP), "
                "(2, 'Owner', 'owner', 'owner@test.dev', 'x', 'viewer', true, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO tournaments "
                "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
                "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                "owner_organization_id, created_at) "
                "VALUES ('Transferred Cup', 'football', 'sports', 'league', 'draft', "
                "8, 1, 20, 3, 1, 0, 1, 2, NULL, CURRENT_TIMESTAMP)"
            )
        )

    with pytest.raises(RuntimeError, match="individual owner differs from its creator"):
        run_migration(engine, "downgrade", "0004_organizations")
    check_database_revision(engine)


def test_0005_downgrade_preserves_individual_tournaments(engine):
    reset_schema(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, name, username, email, password_hash, role, is_active, created_at) "
                "VALUES (1, 'Creator', 'creator', 'creator@test.dev', 'x', 'organizer', true, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO tournaments "
                "(name, sport, category, format, status, max_teams, min_squad, max_squad, "
                "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                "owner_organization_id, created_at) "
                "VALUES ('Individual Cup', 'football', 'sports', 'draft', 'draft', 8, 1, 20, "
                "3, 1, 0, 1, 1, NULL, CURRENT_TIMESTAMP)"
            )
        )

    set_sqlite_foreign_keys(engine, True)
    run_migration(engine, "downgrade", "0004_organizations")
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1
        assert connection.scalar(
            text("SELECT count(*) FROM tournaments WHERE name = 'Individual Cup'")
        ) == 1
        assert "owner_user_id" not in {
            column["name"] for column in inspect(connection).get_columns("tournaments")
        }
