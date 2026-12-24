"""Fill the database with demo data.

Run from the backend folder:  python -m app.seed
This DELETES the existing database tables (streaming channels too), rebuilds the schema through
the Alembic migrations (so the API's startup revision check passes), and adds the demo data.

Demo accounts (password for all: arena123):
  admin@arenahub.dev      Admin (moderation and the audit log: /admin)
  organizer@arenahub.dev  Organizer
  scorer@arenahub.dev     Scorer
  viewer@arenahub.dev     Viewer (follows Campus Cup and Freshers Futsal)
  cs@arenahub.dev         Team Captain (CS Dept) ... and more captains below
"""
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from .database import engine as app_engine
from .migrations import reset_schema
from .services.usernames import username_from_email
from .models import (
    Channel,
    MatchStatus,
    Player,
    Role,
    Team,
    TeamStatus,
    Tournament,
    TournamentFollow,
    TournamentFormat,
    TournamentStatus,
    User,
    utcnow,
)
from .schemas import ResultIn
from .services.cricket import record_cricket_result
from .services.fixtures import generate_fixtures, record_result
from .services.audit import audit, result_of, score_text, teams_of
from .services.notifications import notify
from .security import hash_password

PASSWORD = "arena123"

DEPARTMENTS = [
    ("CS Dept", "cs"), ("Mech", "mech"), ("EEE", "eee"), ("Civil", "civil"),
    ("Arts", "arts"), ("Business", "business"), ("Law", "law"), ("Medicine", "medicine"),
]
FIRST_NAMES = ["Rahim", "Karim", "Nafis", "Tanvir", "Sakib", "Arif", "Imran", "Fahim",
               "Rafi", "Shuvo", "Tamim", "Ayon", "Mahin", "Zubair", "Nabil", "Rakib"]


def squad(n: int, offset: int) -> list[Player]:
    return [
        Player(name=f"{FIRST_NAMES[(i + offset) % len(FIRST_NAMES)]} {chr(65 + (i + offset) % 26)}.",
               jersey_number=i + 1)
        for i in range(n)
    ]


def run(engine: Engine | None = None):
    engine = engine or app_engine
    reset_schema(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()

    taken_usernames: set[str] = set()

    def user(name, email, role, username=None):
        username = username or username_from_email(email, taken_usernames)
        u = User(name=name, username=username, email=email,
                 password_hash=hash_password(PASSWORD), role=role)
        db.add(u)
        return u

    admin = user("Admin", "admin@arenahub.dev", Role.admin)
    organizer = user("Sports Club", "organizer@arenahub.dev", Role.organizer)
    scorer = user("Referee Hasan", "scorer@arenahub.dev", Role.scorer)
    viewer = user("Student Viewer", "viewer@arenahub.dev", Role.viewer)
    democaptain = user("Demo Captain", "democaptain@arenahub.dev", Role.captain, "democaptain")
    demoplayer = user("Demo Player", "demoplayer@arenahub.dev", Role.player, "demoplayer")
    captains = {slug: user(f"{name} Captain", f"{slug}@arenahub.dev", Role.captain)
                for name, slug in DEPARTMENTS}
    gamers = {slug: user(f"{name} Captain", f"{slug}@arenahub.dev", Role.captain)
              for name, slug in [("Nova", "nova"), ("Hexa", "hexa"), ("Rift", "rift")]}
    db.flush()

    # Demo reusable team owned by democaptain, with an accepted demo player.
    db.add(Team(
        tournament_id=None,
        name="Demo Squad",
        captain_id=democaptain.id,
        status=TeamStatus.pending,
        players=[Player(
            user_id=demoplayer.id,
            name=demoplayer.name,
            jersey_number=10,
            position="Midfielder",
            member_status="accepted",
        )],
    ))

    # 1) League: Campus Cup (football) — in progress, some results in
    league = Tournament(
        name="Campus Cup", sport="football", category="sports", format=TournamentFormat.league,
        status=TournamentStatus.registration_closed, start_date="2026-12-14", end_date="2026-12-28",
        venue="UIU Main Field", max_teams=6, min_squad=7, max_squad=15, organizer_id=organizer.id,
        rules="7-a-side, 2 x 20 minute halves. Win 3 pts, draw 1 pt.",
    )
    db.add(league)
    db.flush()
    league_teams = []
    for i, (name, slug) in enumerate(DEPARTMENTS[:6]):
        t = Team(tournament=league, name=name, captain_id=captains[slug].id,
                 status=TeamStatus.approved, players=squad(9, i * 3))
        if i == 0:
            t.players.append(Player(
                user_id=demoplayer.id,
                name=demoplayer.name,
                jersey_number=10,
                position="Midfielder",
                member_status="accepted",
            ))
        db.add(t)
        league_teams.append(t)
    db.flush()
    matches = generate_fixtures(db, league, league_teams, shuffle=False, double=False)
    league.status = TournamentStatus.in_progress
    scores = [(3, 1), (1, 1), (2, 0), (0, 2), (2, 2), (1, 0), (4, 1), (0, 0), (1, 3)]
    for m, (h, a) in zip(sorted(matches, key=lambda x: (x.round, x.position)), scores):
        m.scorer_id = scorer.id
        record_result(db, m, h, a, None)
    for m in matches:
        m.scorer_id = scorer.id
        m.scheduled_at = f"2026-12-{14 + m.round * 2}T15:00+06:00"  # Dhaka time

    # 2) Knockout: Inter-Dept Cup (football) — quarter-finals partly played
    cup = Tournament(
        name="Inter-Dept Cup", sport="football", category="sports", format=TournamentFormat.knockout,
        status=TournamentStatus.registration_closed, start_date="2027-01-05", end_date="2027-01-12",
        venue="UIU Turf", max_teams=8, min_squad=5, max_squad=12, organizer_id=organizer.id,
        rules="5-a-side knockout. Draws go to penalties.",
    )
    db.add(cup)
    db.flush()
    cup_teams = []
    for i, (name, slug) in enumerate(DEPARTMENTS):
        t = Team(tournament=cup, name=name, captain_id=captains[slug].id,
                 status=TeamStatus.approved, players=squad(6, i * 2))
        db.add(t)
        cup_teams.append(t)
    db.flush()
    cup_matches = generate_fixtures(db, cup, cup_teams, shuffle=False, double=False)
    cup.status = TournamentStatus.in_progress
    qf = sorted([m for m in cup_matches if m.round == 1], key=lambda m: m.position)
    for m in cup_matches:
        m.scorer_id = scorer.id
    record_result(db, qf[0], 3, 1, None)
    record_result(db, qf[1], 2, 2, qf[1].home_team_id)  # won on penalties

    # 3) Esports: Valorant Campus Open — registration open, teams waiting
    val = Tournament(
        name="Valorant Campus Open", sport="valorant", category="esports",
        format=TournamentFormat.knockout, status=TournamentStatus.registration_open,
        start_date="2027-01-20", max_teams=8, min_squad=5, max_squad=7,
        organizer_id=organizer.id, rules="Best of 3, final best of 5.",
    )
    db.add(val)
    db.flush()
    for i, (name, slug) in enumerate([("Nova", "nova"), ("Hexa", "hexa"), ("Rift", "rift")]):
        status = TeamStatus.approved if i == 0 else TeamStatus.pending
        db.add(Team(tournament=val, name=name, captain_id=gamers[slug].id,
                    status=status, players=squad(5, i * 5)))
        notify(db, organizer.id, "team_registered",
               f"{name} registered for {val.name} and is waiting for approval.", f"/tournaments/{val.id}")

    # 4) Cricket: Winter T20 (league) — two matchdays played, one washed out; NRR decides the table
    t20 = Tournament(
        name="Winter T20", sport="cricket", category="sports", format=TournamentFormat.league,
        status=TournamentStatus.registration_closed, start_date="2027-01-08", end_date="2027-01-30",
        venue="UIU Cricket Ground", max_teams=6, min_squad=11, max_squad=15, organizer_id=organizer.id,
        rules="20 overs a side. Win 2 pts, tie or no result 1 pt. Ties in the table: net run rate.",
        overs_per_innings=20, points_win=2, points_draw=1, points_loss=0,
    )
    db.add(t20)
    db.flush()
    t20_teams = []
    for i, (name, slug) in enumerate(DEPARTMENTS[:6]):
        t = Team(tournament=t20, name=f"{name} XI", captain_id=captains[slug].id,
                 status=TeamStatus.approved, players=squad(11, i * 4))
        db.add(t)
        t20_teams.append(t)
    db.flush()
    t20_matches = sorted(generate_fixtures(db, t20, t20_teams, shuffle=False, double=False),
                         key=lambda m: (m.round, m.position))
    t20.status = TournamentStatus.in_progress
    # (home runs, wickets, overs), (away runs, wickets, overs), who batted first; None = washed out
    cards = [
        ((168, 6, "20"), (142, 10, "18.4"), "home"),
        ((151, 8, "20"), (152, 4, "17.3"), "home"),
        ((133, 10, "19.1"), (134, 7, "19.5"), "home"),
        ((187, 4, "20"), (160, 9, "20"), "home"),
        None,
        ((120, 10, "17.2"), (121, 2, "14"), "home"),
    ]
    for i, (m, card) in enumerate(zip(t20_matches, cards)):
        m.scheduled_at = f"2027-01-{8 + m.round * 2:02d}T{'14' if m.position % 2 else '10'}:00+06:00"
        if card is None:
            record_cricket_result(db, m, ResultIn(no_result=True))
            continue
        (hr, hw, ho), (ar, aw, ao), first = card
        record_cricket_result(db, m, ResultIn(
            home_score=hr, home_wickets=hw, home_overs=ho, away_score=ar, away_wickets=aw, away_overs=ao,
            batted_first_team_id=m.home_team_id if first == "home" else m.away_team_id,
        ))
    for m in t20_matches[len(cards):]:
        m.scheduled_at = f"2027-01-{8 + m.round * 2:02d}T{'14' if m.position % 2 else '10'}:00+06:00"

    # 5) Groups + knockout: Freshers Futsal — 8 teams in 2 groups, two matchdays of three played;
    # the semi-finals wait as "Group A winner v Group B runner-up" until the groups finish.
    futsal = Tournament(
        name="Freshers Futsal", sport="football", category="sports", format=TournamentFormat.groups,
        status=TournamentStatus.registration_closed, start_date="2027-02-01", end_date="2027-02-12",
        venue="UIU Indoor Court", max_teams=8, min_squad=5, max_squad=10, organizer_id=organizer.id,
        rules="5-a-side, 2 x 15 minutes. Two groups of four; the top two of each reach the semi-finals. "
              "Group ties: points, goal difference, goals scored. Knockout draws go to penalties.",
        group_count=2, advance_per_group=2,
    )
    db.add(futsal)
    db.flush()
    futsal_teams = []
    for i, (name, slug) in enumerate(DEPARTMENTS):
        t = Team(tournament=futsal, name=f"{name} Fives", captain_id=captains[slug].id,
                 status=TeamStatus.approved, players=squad(6, i * 2))
        db.add(t)
        futsal_teams.append(t)
    db.flush()
    futsal_matches = sorted(generate_fixtures(db, futsal, futsal_teams, shuffle=False, double=False),
                            key=lambda m: (m.round, m.position))
    futsal.status = TournamentStatus.in_progress
    group_scores = [(3, 1), (2, 2), (1, 0), (0, 2), (4, 2), (1, 1), (0, 1), (2, 3)]  # matchdays 1 and 2
    for m in futsal_matches:
        m.scheduled_at = f"2027-02-{m.round * 2 - 1:02d}T{15 + m.position}:00+06:00"
    for m, (home, away) in zip([m for m in futsal_matches if m.group_label], group_scores):
        record_result(db, m, home, away, None)

    # Follows: the viewer follows Campus Cup and Freshers Futsal (see /following), the demo captain
    # follows Freshers Futsal too. The viewer's bell already holds the news a follower would have had.
    db.flush()
    db.add_all([
        TournamentFollow(user_id=viewer.id, tournament_id=league.id),
        TournamentFollow(user_id=viewer.id, tournament_id=futsal.id),
        TournamentFollow(user_id=democaptain.id, tournament_id=futsal.id),
    ])
    notify(db, viewer.id, "fixture_published", f"Fixtures for {futsal.name} are published.",
           f"/tournaments/{futsal.id}")
    for t, played in ((league, matches), (futsal, futsal_matches)):
        last = max((m for m in played if m.status == MatchStatus.completed and not m.is_bye),
                   key=lambda m: (m.round, m.position))
        notify(db, viewer.id, "result_available",
               f"Result available: {last.home_team.name} {last.home_score}–{last.away_score} "
               f"{last.away_team.name} ({t.name}).", f"/tournaments/{t.id}")

    # 6) Moderation: a spam tournament an admin has hidden (only its organizer and admins see it).
    spam = Tournament(
        name="Win A Phone Cup", sport="football", category="sports", format=TournamentFormat.knockout,
        status=TournamentStatus.registration_open, start_date="2027-03-01", max_teams=8, min_squad=1,
        max_squad=10, organizer_id=organizer.id, rules="Register now and win a free phone!",
        hidden_at=utcnow(), hidden_by_id=admin.id,
        hidden_reason="Spam: promises prizes for signing up; not a real tournament.",
    )
    db.add(spam)
    db.flush()
    notify(db, organizer.id, "tournament_hidden",
           f"An admin hid {spam.name}: {spam.hidden_reason} Only you and the admins can see it until it's unhidden.",
           f"/tournaments/{spam.id}")

    # The audit log, as if these had been done through the app (the seed writes the tables directly).
    def log(actor, action, summary, entity, entity_id, tournament, before=None, after=None):
        audit(db, actor, action, summary, entity=entity, entity_id=entity_id, tournament=tournament,
              before=before, after=after)

    for t in (league, cup, val, t20, futsal, spam):
        log(organizer, "tournament.created", f"Created {t.name}", "tournament", t.id, t,
            after={"name": t.name, "sport": t.sport, "format": t.format})
    nova = next(team for team in val.teams if team.name == "Nova")
    log(organizer, "team.reviewed", f"Nova in {val.name}: pending → approved", "team", nova.id, val,
        before={"status": "pending", "note": None}, after={"status": "approved", "note": None})
    log(organizer, "fixtures.generated", f"Generated {len(matches)} fixtures for {league.name}", "tournament",
        league.id, league, after={"matches": len(matches), "teams": len(league_teams), "shuffle": False,
                                  "double_round_robin": False})
    upcoming = min((m for m in matches if m.status != MatchStatus.completed), key=lambda m: (m.round, m.position))
    log(organizer, "match.updated", f"{teams_of(upcoming)} ({league.name}): changed scheduled_at", "match",
        upcoming.id, league, before={"scheduled_at": "2026-12-20T15:00+06:00"},
        after={"scheduled_at": upcoming.scheduled_at})
    fixed = max((m for m in matches if m.status == MatchStatus.completed), key=lambda m: (m.round, m.position))
    first_entry = {**result_of(fixed), "home_score": fixed.home_score, "away_score": fixed.home_score,
                   "winner_team_id": None}
    log(scorer, "match.result_entered", f"{teams_of(fixed)} ({league.name}): result entered, "
        f"{score_text(first_entry)}", "match", fixed.id, league,
        before={"status": "scheduled", "home_score": None, "away_score": None}, after=first_entry)
    log(organizer, "match.result_corrected", f"{teams_of(fixed)} ({league.name}): result corrected, "
        f"{score_text(first_entry)} → {score_text(result_of(fixed))}", "match", fixed.id, league,
        before=first_entry, after=result_of(fixed))
    log(organizer, "tournament.status_changed", f"{spam.name}: draft → registration open", "tournament",
        spam.id, spam, before={"status": "draft"}, after={"status": "registration_open"})
    log(admin, "tournament.hidden", f"Hid {spam.name}: {spam.hidden_reason}", "tournament", spam.id, spam,
        before={"hidden": False}, after={"hidden": True, "reason": spam.hidden_reason})

    # A streaming channel for the league, owned by the organizer (go live from /studio/campus-cup-live)
    db.add(Channel(
        slug="campus-cup-live", title="Campus Cup · Live", sport="football",
        description="Matchday streams from the UIU Turf.", home_team="CS Dept", away_team="Mech",
        owner_id=organizer.id,
    ))

    db.commit()
    db.close()
    print("Seeded. Log in with e.g. organizer@arenahub.dev / arena123")


if __name__ == "__main__":
    run()
