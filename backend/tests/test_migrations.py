"""Migrations are the only source of the schema: the seed must leave a database the API accepts.

PostgreSQL tests run when ARENAHUB_TEST_POSTGRES_URL points at a throwaway database, e.g.
ARENAHUB_TEST_POSTGRES_URL=postgresql+psycopg://postgres@127.0.0.1:5432/arenahub_test
(its ArenaHub tables are dropped and recreated).
"""
import os

import pytest
from alembic import command
from sqlalchemy import create_engine, func, inspect, select, text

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


# Demo data: 17 users (incl. Demo Captain and Demo Player), 6 tournaments (one hidden), 1 streaming channel.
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
    assert counts(engine) == (17, 6, 1)
    with engine.connect() as c:  # the viewer follows two tournaments, Demo Captain one
        assert c.scalar(text("SELECT count(*) FROM tournament_follows")) == 3
        assert c.scalar(text("SELECT count(*) FROM tournaments WHERE hidden_at IS NOT NULL")) == 1
        assert c.scalar(text("SELECT count(*) FROM audit_log")) == 13


def test_seed_repairs_database_built_without_migrations(engine):
    """Databases created by the old seed (create_all, no alembic_version) — like existing dev DBs."""
    reset_schema(engine)
    with engine.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))
    with pytest.raises(RuntimeError, match="revision mismatch"):
        check_database_revision(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (17, 6, 1)


def test_seed_is_repeatable(engine):
    seed.run(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (17, 6, 1)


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


def test_live_scoring_round_trips(engine):
    """0006 adds match events and the live/finished statuses; downgrading puts started matches back
    to scheduled (their score only existed as events) and drops the events."""
    seed.run(engine)
    with engine.begin() as c:
        match_id, home = c.execute(text(
            "SELECT id, home_team_id FROM matches WHERE status = 'scheduled' AND home_team_id IS NOT NULL "
            "AND away_team_id IS NOT NULL ORDER BY id LIMIT 1")).one()
        c.execute(text("UPDATE matches SET status = 'live', home_score = 1, away_score = 0, version = 1, "
                       "period = '1H' WHERE id = :m"), {"m": match_id})
        c.execute(text("INSERT INTO match_events (match_id, seq, kind, team_id, value, created_at) "
                       "VALUES (:m, 1, 'goal', :t, 1, CURRENT_TIMESTAMP)"), {"m": match_id, "t": home})
        # the same device re-sending an event is stored once
        c.execute(text("UPDATE match_events SET client_id = 'phone-1' WHERE match_id = :m"), {"m": match_id})
    with pytest.raises(Exception):
        with engine.begin() as c:
            c.execute(text("INSERT INTO match_events (match_id, seq, kind, client_id, value, created_at) "
                           "VALUES (:m, 2, 'goal', 'phone-1', 1, CURRENT_TIMESTAMP)"), {"m": match_id})

    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0005_channel_match")
        row = c.execute(text("SELECT status, home_score FROM matches WHERE id = :m"), {"m": match_id}).one()
        assert (row.status, row.home_score) == ("scheduled", None)
        if engine.dialect.name == "postgresql":
            labels = c.scalars(text("SELECT enumlabel FROM pg_enum JOIN pg_type t ON t.oid = enumtypid "
                                    "WHERE t.typname = 'matchstatus' ORDER BY enumsortorder")).all()
            assert labels == ["scheduled", "completed"]
    engine.dispose()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        c.execute(text("UPDATE matches SET status = 'finished' WHERE id = :m"), {"m": match_id})
    check_database_revision(engine)


def test_cricket_round_trips(engine):
    """0008 adds the cricket columns and gives existing cricket tournaments a 20-over quota."""
    seed.run(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0007_channel_stop")
        t_id = c.scalar(text("SELECT id FROM tournaments ORDER BY id LIMIT 1"))
        c.execute(text("UPDATE tournaments SET sport = ' Cricket' WHERE id = :t"), {"t": t_id})
    engine.dispose()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        rows = c.execute(text("SELECT id, sport, overs_per_innings FROM tournaments")).all()
        assert {r.id: r.overs_per_innings for r in rows}[t_id] == 20
        # The seeded Winter T20 is cricket too; every other sport stays without a quota.
        assert all((r.overs_per_innings == 20) == (r.sport.strip().lower() == "cricket") for r in rows)
        match_id, home = c.execute(text(
            "SELECT id, home_team_id FROM matches WHERE home_team_id IS NOT NULL ORDER BY id LIMIT 1")).one()
        c.execute(text("UPDATE matches SET home_wickets = 10, home_balls = 111, batted_first_team_id = :h "
                       "WHERE id = :m"), {"m": match_id, "h": home})
        assert c.scalar(text("SELECT no_result FROM matches WHERE id = :m"), {"m": match_id}) in (False, 0)
    fks = inspect(engine).get_foreign_keys("matches")
    assert any(fk["constrained_columns"] == ["batted_first_team_id"] and fk["referred_table"] == "teams"
               for fk in fks)
    if engine.dialect.name == "postgresql":  # SQLite only enforces foreign keys when asked to
        with pytest.raises(Exception):
            with engine.begin() as c:
                c.execute(text("UPDATE matches SET batted_first_team_id = 999999 WHERE id = :m"),
                          {"m": match_id})
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0007_channel_stop")
    engine.dispose()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    check_database_revision(engine)


def test_group_stage_round_trips(engine):
    """0009 adds the groups format and its columns; downgrading turns groups tournaments into leagues."""
    seed.run(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        t_id = c.scalar(text("SELECT id FROM tournaments ORDER BY id LIMIT 1"))
        c.execute(text("UPDATE tournaments SET format = 'groups', group_count = 2, advance_per_group = 2 "
                       "WHERE id = :t"), {"t": t_id})
        team_id = c.scalar(text("SELECT id FROM teams WHERE tournament_id = :t ORDER BY id LIMIT 1"), {"t": t_id})
        c.execute(text("UPDATE teams SET group_label = 'A' WHERE id = :id"), {"id": team_id})
        c.execute(text("UPDATE matches SET group_label = 'A', home_from = 'A1', away_from = 'B2' "
                       "WHERE tournament_id = :t"), {"t": t_id})
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0008_cricket")
    engine.dispose()
    assert "group_label" not in {col["name"] for col in inspect(engine).get_columns("matches")}
    assert "group_count" not in {col["name"] for col in inspect(engine).get_columns("tournaments")}
    with engine.begin() as c:
        assert c.scalar(text("SELECT format FROM tournaments WHERE id = :t"), {"t": t_id}) == "league"
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        c.execute(text("UPDATE tournaments SET format = 'groups', group_count = 4 WHERE id = :t"), {"t": t_id})
        assert c.scalar(text("SELECT format FROM tournaments WHERE id = :t"), {"t": t_id}) == "groups"
        assert c.scalar(text("SELECT group_label FROM teams WHERE id = :id"), {"id": team_id}) is None
    check_database_revision(engine)


def test_follows_round_trip(engine):
    """0010 adds tournament_follows; a follow goes with its tournament."""
    seed.run(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0009_group_stage")
    engine.dispose()
    assert "tournament_follows" not in inspect(engine).get_table_names()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        if engine.dialect.name == "sqlite":
            c.execute(text("PRAGMA foreign_keys = ON"))
        t_id = c.scalar(text("SELECT id FROM tournaments WHERE status = 'draft' ORDER BY id LIMIT 1"))
        if t_id is None:  # no draft in the seed: make a throwaway one
            org = c.scalar(text("SELECT id FROM users ORDER BY id LIMIT 1"))
            c.execute(text("INSERT INTO tournaments (name, sport, category, format, status, max_teams, "
                           "min_squad, max_squad, points_win, points_draw, points_loss, organizer_id, "
                           "created_at) VALUES ('Tmp', 'football', 'sports', 'league', 'draft', 8, 1, 20, "
                           "3, 1, 0, :o, CURRENT_TIMESTAMP)"), {"o": org})
            t_id = c.scalar(text("SELECT max(id) FROM tournaments"))
        user = c.scalar(text("SELECT id FROM users ORDER BY id LIMIT 1"))
        c.execute(text("INSERT INTO tournament_follows (user_id, tournament_id, created_at) "
                       "VALUES (:u, :t, CURRENT_TIMESTAMP)"), {"u": user, "t": t_id})
        c.execute(text("DELETE FROM tournaments WHERE id = :t"), {"t": t_id})
        assert c.scalar(text("SELECT count(*) FROM tournament_follows")) == 0
    check_database_revision(engine)


def test_moderation_round_trip(engine):
    """0011 adds audit_log and the hide columns; an entry outlives its tournament and actor."""
    seed.run(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "0010_follows")
    engine.dispose()
    assert "audit_log" not in inspect(engine).get_table_names()
    assert "hidden_at" not in {col["name"] for col in inspect(engine).get_columns("tournaments")}
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
    engine.dispose()
    with engine.begin() as c:
        if engine.dialect.name == "sqlite":
            c.execute(text("PRAGMA foreign_keys = ON"))
        org = c.scalar(text("SELECT id FROM users ORDER BY id LIMIT 1"))
        c.execute(text("INSERT INTO tournaments (name, sport, category, format, status, max_teams, min_squad, "
                       "max_squad, points_win, points_draw, points_loss, organizer_id, created_at, hidden_at, "
                       "hidden_by_id, hidden_reason) VALUES ('Tmp', 'football', 'sports', 'league', 'draft', 8, 1, "
                       "20, 3, 1, 0, :o, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, :o, 'spam')"), {"o": org})
        t_id = c.scalar(text("SELECT max(id) FROM tournaments"))
        c.execute(text("INSERT INTO audit_log (actor_id, action, entity, entity_id, tournament_id, summary, "
                       "before, after, created_at) VALUES (:o, 'tournament.updated', 'tournament', :t, :t, 's', "
                       "'{\"venue\": null}', '{\"venue\": \"X\"}', CURRENT_TIMESTAMP)"), {"o": org, "t": t_id})
        c.execute(text("DELETE FROM tournaments WHERE id = :t"), {"t": t_id})
        assert c.scalar(text("SELECT count(*) FROM audit_log WHERE entity_id = :t AND tournament_id IS NULL"),
                        {"t": t_id}) == 1
    check_database_revision(engine)
