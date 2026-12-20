
"""Migrations are the only source of the schema: the seed must leave a database the API accepts.

PostgreSQL tests require an explicitly configured disposable database at:
127.0.0.1:5432/arenahub_stage310_test

Its ArenaHub tables and migration record are dropped and recreated.
"""
import os
import sys
from unittest.mock import MagicMock

import pytest
from alembic import command
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app import seed
from app.main import check_database_revision
from app.migrations import alembic_config, reset_schema
from app.models import Channel, Tournament, User

PG_URL = os.environ.get("ARENAHUB_TEST_POSTGRES_URL")
POSTGRES_TEST_DATABASE = "arenahub_stage310_test"
POSTGRES_TEST_HOST = "127.0.0.1"
POSTGRES_TEST_PORT = 5432


def sqlite_engine(tmp_path):
    return create_engine(f"sqlite:///{tmp_path / 'arenahub.db'}")


def pg_engine():
    if not PG_URL:
        pytest.skip("set ARENAHUB_TEST_POSTGRES_URL to run PostgreSQL migration tests")

    try:
        url = make_url(PG_URL)
    except Exception as exc:
        raise RuntimeError("Invalid ARENAHUB_TEST_POSTGRES_URL.") from exc

    # Validate the supplied URL before opening any connection.
    if (
        url.get_backend_name() != "postgresql"
        or url.database != POSTGRES_TEST_DATABASE
        or url.host != POSTGRES_TEST_HOST
        or url.port != POSTGRES_TEST_PORT
    ):
        raise RuntimeError(
            "Destructive PostgreSQL migration tests require exactly "
            f"'{POSTGRES_TEST_HOST}:{POSTGRES_TEST_PORT}/"
            f"{POSTGRES_TEST_DATABASE}' using PostgreSQL."
        )

    engine = create_engine(PG_URL)

    try:
        with engine.connect() as connection:
            database_name, server_address, server_port = connection.execute(
                text(
                    "SELECT current_database(), "
                    "host(inet_server_addr()), "
                    "inet_server_port()"
                )
            ).one()

        # Verify the actual connected server, not only the supplied URL.
        if (
            database_name != POSTGRES_TEST_DATABASE
            or server_address != POSTGRES_TEST_HOST
            or server_port != POSTGRES_TEST_PORT
        ):
            raise RuntimeError(
                "Connected PostgreSQL server does not match the approved "
                f"test endpoint '{POSTGRES_TEST_HOST}:{POSTGRES_TEST_PORT}/"
                f"{POSTGRES_TEST_DATABASE}'."
            )

    except Exception:
        engine.dispose()
        raise

    return engine


def _stub_pg_engine(
    monkeypatch,
    database_name=POSTGRES_TEST_DATABASE,
    server_address=POSTGRES_TEST_HOST,
    server_port=POSTGRES_TEST_PORT,
):
    connection = MagicMock()
    connection.execute.return_value.one.return_value = (
        database_name,
        server_address,
        server_port,
    )

    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection
    connection_context.__exit__.return_value = False

    engine = MagicMock()
    engine.connect.return_value = connection_context

    monkeypatch.setattr(
        sys.modules[__name__],
        "PG_URL",
        (
            "postgresql+psycopg://test@"
            f"{POSTGRES_TEST_HOST}:{POSTGRES_TEST_PORT}/"
            f"{POSTGRES_TEST_DATABASE}"
        ),
    )
    monkeypatch.setattr(
        sys.modules[__name__],
        "create_engine",
        lambda _: engine,
    )

    return engine, connection_context, connection


def test_pg_engine_accepts_stage310_database(monkeypatch):
    engine, connection_context, connection = _stub_pg_engine(monkeypatch)

    assert pg_engine() is engine

    connection.execute.assert_called_once()
    sql_statement = connection.execute.call_args.args[0]
    assert "current_database()" in str(sql_statement)
    assert "inet_server_addr()" in str(sql_statement)
    assert "inet_server_port()" in str(sql_statement)

    connection_context.__exit__.assert_called_once()
    engine.dispose.assert_not_called()


def test_pg_engine_rejects_other_database_and_disposes_engine(monkeypatch):
    engine, connection_context, _ = _stub_pg_engine(
        monkeypatch,
        database_name="arenahub",
    )

    with pytest.raises(RuntimeError, match="does not match"):
        pg_engine()

    connection_context.__exit__.assert_called_once()
    engine.dispose.assert_called_once()


def test_pg_engine_rejects_wrong_server_address_and_disposes_engine(monkeypatch):
    engine, connection_context, _ = _stub_pg_engine(
        monkeypatch,
        server_address="192.168.1.10",
    )

    with pytest.raises(RuntimeError, match="does not match"):
        pg_engine()

    connection_context.__exit__.assert_called_once()
    engine.dispose.assert_called_once()


def test_pg_engine_rejects_wrong_server_port_and_disposes_engine(monkeypatch):
    engine, connection_context, _ = _stub_pg_engine(
        monkeypatch,
        server_port=5433,
    )

    with pytest.raises(RuntimeError, match="does not match"):
        pg_engine()

    connection_context.__exit__.assert_called_once()
    engine.dispose.assert_called_once()


def test_pg_engine_rejects_wrong_database_url_before_connecting(monkeypatch):
    monkeypatch.setattr(
        sys.modules[__name__],
        "PG_URL",
        "postgresql+psycopg://test@127.0.0.1:5432/arenahub",
    )

    create_engine_mock = MagicMock()
    monkeypatch.setattr(
        sys.modules[__name__],
        "create_engine",
        create_engine_mock,
    )

    with pytest.raises(RuntimeError, match="require exactly"):
        pg_engine()

    create_engine_mock.assert_not_called()


def test_pg_engine_rejects_wrong_host_before_connecting(monkeypatch):
    monkeypatch.setattr(
        sys.modules[__name__],
        "PG_URL",
        (
            "postgresql+psycopg://test@localhost:5432/"
            "arenahub_stage310_test"
        ),
    )

    create_engine_mock = MagicMock()
    monkeypatch.setattr(
        sys.modules[__name__],
        "create_engine",
        create_engine_mock,
    )

    with pytest.raises(RuntimeError, match="require exactly"):
        pg_engine()

    create_engine_mock.assert_not_called()


def test_pg_engine_rejects_wrong_port_before_connecting(monkeypatch):
    monkeypatch.setattr(
        sys.modules[__name__],
        "PG_URL",
        (
            "postgresql+psycopg://test@127.0.0.1:5433/"
            "arenahub_stage310_test"
        ),
    )

    create_engine_mock = MagicMock()
    monkeypatch.setattr(
        sys.modules[__name__],
        "create_engine",
        create_engine_mock,
    )

    with pytest.raises(RuntimeError, match="require exactly"):
        pg_engine()

    create_engine_mock.assert_not_called()


def test_pg_engine_rejects_non_postgresql_url_before_connecting(monkeypatch):
    monkeypatch.setattr(
        sys.modules[__name__],
        "PG_URL",
        "sqlite:///arenahub_stage310_test",
    )

    create_engine_mock = MagicMock()
    monkeypatch.setattr(
        sys.modules[__name__],
        "create_engine",
        create_engine_mock,
    )

    with pytest.raises(RuntimeError, match="require exactly"):
        pg_engine()

    create_engine_mock.assert_not_called()


def test_pg_engine_disposes_engine_when_connection_fails(monkeypatch):
    engine, _, _ = _stub_pg_engine(monkeypatch)
    engine.connect.side_effect = OSError("connection failed")

    with pytest.raises(OSError, match="connection failed"):
        pg_engine()

    engine.dispose.assert_called_once()


def test_pg_engine_disposes_engine_when_server_verification_fails(monkeypatch):
    engine, connection_context, connection = _stub_pg_engine(monkeypatch)

    connection.execute.return_value.one.side_effect = OSError(
        "verification failed"
    )

    with pytest.raises(OSError, match="verification failed"):
        pg_engine()

    connection_context.__exit__.assert_called_once()
    engine.dispose.assert_called_once()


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
        if connection.dialect.name == "postgresql":
            for table_name in (
                "users",
                "organizations",
                "tournaments",
                "teams",
                "players",
                "matches",
            ):
                connection.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                        f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table_name}"
                    )
                )


# Demo data: 17 users (incl. Demo Captain and Demo Player), 3 tournaments, 1 streaming channel.
def counts(engine):
    with engine.connect() as connection:
        return tuple(
            connection.scalar(select(func.count()).select_from(model))
            for model in (User, Tournament, Channel)
        )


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
    """Databases created by the old seed (create_all, no alembic_version)."""
    reset_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))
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
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.downgrade(cfg, "base")
        if engine.dialect.name == "postgresql":
            assert connection.scalar(
                text("select count(*) from pg_type where typtype = 'e'")
            ) == 0
        command.upgrade(cfg, "head")
    check_database_revision(engine)


def test_0002_backfills_usernames_for_existing_users(engine):
    """Upgrading a populated 0001 database gives every user a valid, unique username."""
    reset_schema(engine)
    cfg = alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.downgrade(cfg, "0001_baseline")

        for i, email in enumerate(
            ["cs@uiu.ac.bd", "CS@other.org", "rahim+test@x.com", "ok.name@x.com"],
            1,
        ):
            connection.execute(
                text(
                    "INSERT INTO users (id, name, email, password_hash, role, is_active, created_at) "
                    "VALUES (:i, 'U', :e, 'x', 'viewer', true, CURRENT_TIMESTAMP)"
                ),
                {"i": i, "e": email},
            )

        connection.execute(
            text(
                "INSERT INTO tournaments (id, name, sport, category, format, status, max_teams, min_squad, "
                "max_squad, points_win, points_draw, points_loss, organizer_id, created_at) VALUES "
                "(1, 'Cup', 'football', 'sports', 'league', 'draft', 8, 1, 10, 3, 1, 0, 1, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO teams (id, tournament_id, name, captain_id, status, created_at) "
                "VALUES (1, 1, 'T', 1, 'pending', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text("INSERT INTO players (id, team_id, name) VALUES (1, 1, 'Old Player')")
        )
        command.upgrade(cfg, "head")

    check_database_revision(engine)
    with engine.connect() as connection:
        names = [
            row[0]
            for row in connection.execute(
                text("SELECT username FROM users ORDER BY id")
            )
        ]
        assert names == ["cs_user", "CS_user2", "rahimtest", "ok.name"]
        assert connection.scalar(
            text("SELECT member_status FROM players WHERE id = 1")
        ) == "accepted"


def test_seed_usernames_follow_signup_rules(engine):
    seed.run(engine)
    with engine.connect() as connection:
        names = [
            row[0]
            for row in connection.execute(text("SELECT username FROM users"))
        ]
    assert len(names) == len({name.lower() for name in names})
    assert all(3 <= len(name) <= 30 for name in names), names


def test_revision_ids_fit_alembic_version_column():
    """alembic_version.version_num is VARCHAR(32). SQLite ignores the limit; PostgreSQL doesn't."""
    from alembic.script import ScriptDirectory

    ids = [
        revision.revision
        for revision in ScriptDirectory.from_config(alembic_config()).walk_revisions()
    ]
    assert ids and all(len(revision_id) <= 32 for revision_id in ids), [
        revision_id for revision_id in ids if len(revision_id) > 32
    ]


def test_player_role_round_trips(engine):
    """0003 adds the player role (a native ENUM value on PostgreSQL)."""
    reset_schema(engine)
    insert = text(
        "INSERT INTO users (name, username, email, password_hash, role, is_active, created_at) "
        "VALUES ('P', 'pl', 'p@x.com', 'x', 'player', true, CURRENT_TIMESTAMP)"
    )
    with engine.begin() as connection:
        connection.execute(insert)

    cfg = alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.downgrade(cfg, "0002_usernames_teams")
        assert connection.scalar(
            text("SELECT role FROM users WHERE username = 'pl'")
        ) == "viewer"

    engine.dispose()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")

    engine.dispose()
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE users SET role = 'player' WHERE username = 'pl'")
        )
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

        indexes = {
            index["name"]
            for index in inspect(connection).get_indexes("tournaments")
        }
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
                "VALUES ('Individual Cup', 'football', 'sports', 'league', 'draft', 8, 1, 20, "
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
            column["name"]
            for column in inspect(connection).get_columns("tournaments")
        }


def test_postgres_enums_includes_all_migration_enum_types():
    from app.migrations import POSTGRES_ENUMS

    assert {
        "matchstatus",
        "teamstatus",
        "tournamentstatus",
        "tournamentformat",
        "role",
        "organizationstatus",
        "organizationmemberrole",
        "organizationmemberstatus",
    }.issubset(set(POSTGRES_ENUMS))


def _sqlite_fk_engine(tmp_path, name="fk_reset.db"):
    from sqlalchemy import event
    from app.database import _enable_sqlite_foreign_keys

    eng = create_engine(f"sqlite:///{tmp_path / name}")
    event.listen(eng, "connect", _enable_sqlite_foreign_keys)
    return eng


def _populate_org_and_tournament_fk_graph(engine):
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, name, username, email, password_hash, role, is_active, created_at) "
                "VALUES "
                "(1, 'Org Owner', 'orgowner', 'orgowner@test.dev', 'x', 'viewer', true, CURRENT_TIMESTAMP), "
                "(2, 'Org Admin', 'orgadmin', 'orgadmin@test.dev', 'x', 'viewer', true, CURRENT_TIMESTAMP), "
                "(3, 'Captain', 'captain', 'captain@test.dev', 'x', 'captain', true, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO organizations "
                "(id, name, slug, owner_user_id, status, created_at) "
                "VALUES (1, 'Campus Org', 'campus-org', 1, 'active', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO organization_members "
                "(id, organization_id, user_id, role, status, invited_by_user_id, created_at) "
                "VALUES (1, 1, 2, 'admin', 'active', 1, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO tournaments "
                "(id, name, sport, category, format, status, max_teams, min_squad, max_squad, "
                "points_win, points_draw, points_loss, organizer_id, owner_user_id, "
                "owner_organization_id, champion_team_id, created_at) "
                "VALUES (1, 'Org Cup', 'football', 'sports', 'knockout', 'completed', "
                "8, 1, 20, 3, 1, 0, 2, NULL, 1, NULL, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO teams "
                "(id, tournament_id, source_team_id, name, captain_id, status, created_at) "
                "VALUES (1, 1, NULL, 'Org Team', 3, 'approved', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO players (id, team_id, user_id, name, member_status) "
                "VALUES (1, 1, 3, 'Captain', 'accepted')"
            )
        )
        connection.execute(
            text("UPDATE tournaments SET champion_team_id = 1 WHERE id = 1")
        )


def test_sqlite_reset_schema_handles_empty_populated_org_fk_cycles_and_repeats(tmp_path):
    eng = _sqlite_fk_engine(tmp_path)
    try:
        # 1. Empty SQLite database reset
        reset_schema(eng)
        check_database_revision(eng)

        # 2. Populated SQLite database with organizations, org-owned tournaments, and tournament/team FK cycle
        _populate_org_and_tournament_fk_graph(eng)
        reset_schema(eng)
        check_database_revision(eng)

        # 3. Repeated reset operations after re-populating
        _populate_org_and_tournament_fk_graph(eng)
        reset_schema(eng)
        check_database_revision(eng)

        # 4. Foreign-key enforcement and integrity check remain enabled after reset
        with eng.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
            assert connection.scalar(text("SELECT count(*) FROM organizations")) == 0
            assert connection.scalar(text("SELECT count(*) FROM tournaments")) == 0

        with pytest.raises(IntegrityError):
            with eng.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO organizations "
                        "(name, slug, owner_user_id, status, created_at) "
                        "VALUES ('Orphan Org', 'orphan-org', 99999, 'active', CURRENT_TIMESTAMP)"
                    )
                )
    finally:
        eng.dispose()


def test_sqlite_reset_schema_restores_foreign_keys_on_drop_failure(tmp_path, monkeypatch):
    from sqlalchemy import MetaData

    eng = _sqlite_fk_engine(tmp_path, "fk_fail.db")
    try:
        reset_schema(eng)
        _populate_org_and_tournament_fk_graph(eng)

        def fail_drop_all(self, bind=None, **_kwargs):
            # Verify FK enforcement is disabled only inside the teardown transaction
            assert bind.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 0
            raise RuntimeError("simulated drop failure")

        monkeypatch.setattr(MetaData, "drop_all", fail_drop_all)

        with pytest.raises(RuntimeError, match="simulated drop failure"):
            reset_schema(eng)

        # Verify FK enforcement is active on the engine after failure
        with eng.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        with pytest.raises(IntegrityError):
            with eng.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO organizations "
                        "(name, slug, owner_user_id, status, created_at) "
                        "VALUES ('Orphan Org', 'orphan-org', 99999, 'active', CURRENT_TIMESTAMP)"
                    )
                )
    finally:
        eng.dispose()


def test_sqlite_drop_tables_restores_fk_on_same_connection_after_failure(tmp_path, monkeypatch):
    from sqlalchemy import MetaData
    from app.migrations import _drop_sqlite_tables

    eng = create_engine(f"sqlite:///{tmp_path / 'same_conn.db'}")
    try:
        reset_schema(eng)
        with eng.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()

            def fail_drop_all(self, bind=None, **_kwargs):
                assert bind is connection
                assert bind.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 0
                raise RuntimeError("boom")

            monkeypatch.setattr(MetaData, "drop_all", fail_drop_all)

            with pytest.raises(RuntimeError, match="boom"):
                _drop_sqlite_tables(eng, {"users", "organizations"})

            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    finally:
        eng.dispose()
