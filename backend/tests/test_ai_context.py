"""What the AI assistant is told: only what the caller may see, with tables and results that match the site."""
import json

import pytest
from conftest import TestSession
from pydantic import ValidationError
from sqlalchemy import select

from app.models import Match, MatchStatus, Team, TeamStatus, Tournament, TournamentFormat, TournamentStatus, User, utcnow
from app.services.ai import context as context_service
from app.services.ai.context import AIContextAccessError, build_ai_context, serialize_ai_context
from app.services.ai.contracts import AIContextSelection


@pytest.fixture
def db(users):
    with TestSession() as session:
        yield session


def user(db, name) -> User:
    return db.scalar(select(User).where(User.username == name))


def cup(db, name="Cup", owner="org", status=TournamentStatus.in_progress, fmt=TournamentFormat.league, **extra) -> Tournament:
    t = Tournament(name=name, sport=extra.pop("sport", "football"), format=fmt, status=status,
                   organizer_id=user(db, owner).id, **extra)
    db.add(t)
    db.commit()
    return t


def team(db, t, name, status=TeamStatus.approved, group=None) -> Team:
    row = Team(tournament_id=t.id, name=name, captain_id=user(db, "cap1").id, status=status, group_label=group,
               review_note="Private review note")
    db.add(row)
    db.commit()
    return row


def match(db, t, home, away, status=MatchStatus.scheduled, score=None, position=1, **extra) -> Match:
    m = Match(tournament_id=t.id, round=extra.pop("round", 1), round_name=extra.pop("round_name", "Matchday 1"),
              position=position, home_team_id=home.id if home else None, away_team_id=away.id if away else None,
              status=status, **extra)
    if score:
        m.home_score, m.away_score = score
        if status == MatchStatus.completed and score[0] != score[1]:
            m.winner_team_id = (home if score[0] > score[1] else away).id
    db.add(m)
    db.commit()
    return m


def build(db, who, **selection) -> dict:
    db.expire_all()
    return build_ai_context(db, user(db, who), AIContextSelection(**selection))


def test_nothing_selected_sends_nothing(db):
    cup(db)
    assert build(db, "viewer") == {}


def test_long_lists_report_the_real_total(db):
    for i in range(14):
        cup(db, f"Cup {i}")
    section = build(db, "viewer", categories=["public_tournaments"])["public_tournaments"]
    assert (section["total"], section["shown"], len(section["items"])) == (14, 10, 10)


def test_an_empty_selection_is_sent_as_zero_not_left_out(db):
    context = build(db, "viewer", categories=["assigned_scorer_matches", "owned_tournaments"])
    assert context["my_assigned_matches"]["total_matches"] == 0
    assert context["my_assigned_matches"]["upcoming_next_first"] == {"total": 0, "shown": 0, "items": []}
    assert context["my_teams_waiting_for_approval"]["total_teams"] == 0
    assert context["my_tournaments"]["total"] == 0


def test_drafts_and_hidden_tournaments_never_reach_the_public_list(db):
    cup(db, "Open Cup")
    cup(db, "Draft Cup", status=TournamentStatus.draft)
    cup(db, "Hidden Cup", hidden_at=utcnow())
    for who in ("viewer", "org", "admin"):
        section = build(db, who, categories=["public_tournaments"])["public_tournaments"]
        assert [t["name"] for t in section["items"]] == ["Open Cup"] and section["total"] == 1


@pytest.mark.parametrize("extra", [{"status": TournamentStatus.draft}, {"hidden_at": utcnow()}])
def test_details_of_a_draft_or_hidden_tournament_only_for_its_organizer_and_admins(db, extra):
    t = cup(db, "Secret Cup", **extra)
    for who in ("viewer", "org2", "scorer", "cap1"):
        with pytest.raises(AIContextAccessError):
            build(db, who, tournament_id=t.id)
    for who in ("org", "admin"):
        assert build(db, who, tournament_id=t.id)["tournament"]["name"] == "Secret Cup"


def test_a_missing_tournament_is_refused_like_a_hidden_one(db):
    with pytest.raises(AIContextAccessError):
        build(db, "admin", tournament_id=999_999)


def test_my_tournaments_are_only_mine_and_count_pending_teams(db):
    mine = cup(db, "Mine", status=TournamentStatus.registration_open)
    team(db, mine, "In")
    team(db, mine, "Waiting", TeamStatus.pending)
    team(db, cup(db, "Theirs", owner="org2"), "Not mine", TeamStatus.pending)
    context = build(db, "org", categories=["owned_tournaments"])
    items = context["my_tournaments"]["items"]
    waiting = context["my_teams_waiting_for_approval"]
    assert (waiting["total_teams"], waiting["tournaments"]["items"]) == (1, [{"tournament": "Mine", "teams_waiting": 1}])
    assert [(t["name"], t["approved_teams"], t["pending_teams"]) for t in items] == [("Mine", 1, 1)]


def test_pending_teams_are_not_shown_to_others(db):
    t = cup(db, status=TournamentStatus.registration_open)
    team(db, t, "Waiting FC", TeamStatus.pending)
    text = serialize_ai_context(build(db, "viewer", categories=["public_tournaments"], tournament_id=t.id))
    assert "Waiting FC" not in text and "pending" not in text


def test_league_details_match_the_site(db, client):
    t = cup(db, "Campus League", venue="Main field", rules="No sliding tackles.")
    a, b, c = (team(db, t, n) for n in ("Alpha", "Beta", "Gamma"))
    match(db, t, a, b, MatchStatus.completed, (3, 1))
    match(db, t, b, c, MatchStatus.completed, (0, 0), position=2)
    match(db, t, c, a, MatchStatus.live, (1, 0), round=2)
    match(db, t, a, c, round=3, scheduled_at="2099-01-10T15:00+06:00", venue="Court 2")
    d = build(db, "viewer", tournament_id=t.id)["tournament"]

    site = client.get(f"/api/v1/tournaments/{t.id}/standings").json()["table"]
    assert [(r["team"], r["points"]) for r in d["table"]["items"]] == [(r["team_name"], r["points"]) for r in site]
    assert d["table"]["items"][0]["team"] == "Alpha"
    assert (d["venue"], d["rules"]) == ("Main field", "No sliding tackles.")
    assert [m["outcome"] for m in d["results_latest_first"]["items"]] == ["0-0 draw", "Alpha won 3-1"]
    live = d["live_or_unconfirmed_matches"]["items"][0]
    assert (live["status"], live["home_score"], live["away_score"]) == ("live", 1, 0) and "outcome" not in live
    upcoming = d["upcoming_matches_next_first"]["items"][0]
    assert upcoming["kickoff"] == "Sat 10 Jan 2099, 15:00 (UTC+06:00)" and "home_score" not in upcoming


def test_groups_format_has_a_table_per_group(db):
    t = cup(db, fmt=TournamentFormat.groups, group_count=2, advance_per_group=1)
    a, b = team(db, t, "A1", group="A"), team(db, t, "A2", group="A")
    c, d = team(db, t, "B1", group="B"), team(db, t, "B2", group="B")
    match(db, t, a, b, MatchStatus.completed, (2, 0), group_label="A")
    match(db, t, c, d, group_label="B", position=2)
    match(db, t, None, None, round=2, round_name="Final", home_from="A1", away_from="B1")
    details = build(db, "viewer", tournament_id=t.id)["tournament"]
    assert [r["team"] for r in details["group_tables"]["A"]["items"]] == ["A1", "A2"]
    assert details["results_latest_first"]["items"][0]["stage"] == "Group A, Matchday 1"
    assert details["upcoming_matches_next_first"]["items"][-1]["home"] == "not decided yet"


def test_knockout_has_a_champion_and_no_table(db):
    t = cup(db, fmt=TournamentFormat.knockout, status=TournamentStatus.completed)
    a, b = team(db, t, "Alpha"), team(db, t, "Beta")
    match(db, t, a, b, MatchStatus.completed, (2, 1), round_name="Final")
    match(db, t, a, None, MatchStatus.completed, position=2, is_bye=True)
    t.champion_team_id = a.id
    db.commit()
    d = build(db, "viewer", tournament_id=t.id)["tournament"]
    assert d["champion"] == "Alpha" and "table" not in d and d["results_latest_first"]["total"] == 1


def test_cricket_has_wickets_run_rate_and_the_result_line(db):
    t = cup(db, sport="cricket", overs_per_innings=20)
    a, b = team(db, t, "CSE"), team(db, t, "EEE")
    m = match(db, t, a, b, MatchStatus.completed, (150, 127), home_wickets=6, away_wickets=9, home_balls=120,
              away_balls=120)
    m.batted_first_team_id = a.id
    db.commit()
    d = build(db, "viewer", tournament_id=t.id)["tournament"]
    assert d["results_latest_first"]["items"][0]["result"] == "CSE won by 23 runs"
    assert d["results_latest_first"]["items"][0]["home_wickets_lost"] == 6
    assert d["table"]["items"][0]["net_run_rate"] == 1.15


def test_a_match_without_a_result_is_not_called_a_draw(db):
    t = cup(db, sport="cricket")
    match(db, t, team(db, t, "A"), team(db, t, "B"), MatchStatus.completed, no_result=True)
    assert build(db, "viewer", tournament_id=t.id)["tournament"]["results_latest_first"]["items"][0]["outcome"] == "no result"


def test_assigned_matches_are_the_scorers_own_without_hidden(db):
    scorer = user(db, "scorer").id
    t, hidden = cup(db, "Open"), cup(db, "Hidden", hidden_at=utcnow())
    a, b = team(db, t, "A"), team(db, t, "B")
    match(db, t, a, b, MatchStatus.completed, (1, 0), scorer_id=scorer)
    match(db, t, b, a, scorer_id=scorer, position=2)
    match(db, t, a, b, scorer_id=user(db, "scorer2").id, position=3)
    match(db, hidden, team(db, hidden, "X"), team(db, hidden, "Y"), scorer_id=scorer)
    mine = build(db, "scorer", categories=["assigned_scorer_matches"])["my_assigned_matches"]
    assert mine["total_matches"] == 2
    assert [m["tournament"] for m in mine["upcoming_next_first"]["items"]] == ["Open"]
    assert [m["outcome"] for m in mine["completed"]["items"]] == ["A won 1-0"]


def test_overdue_matches_are_not_upcoming_and_the_next_match_is_first(db):
    t = cup(db)
    a, b = team(db, t, "A"), team(db, t, "B")
    scorer = user(db, "scorer").id
    times = [None, "2099-01-02T10:00+06:00", "2020-01-01T10:00+06:00", "2099-01-02T09:00+06:00"]
    for i, at in enumerate(times):
        match(db, t, a, b, position=i, venue=f"Court {i}", scheduled_at=at, scorer_id=scorer)
    context = build(db, "scorer", tournament_id=t.id, categories=["assigned_scorer_matches"])
    details, mine = context["tournament"], context["my_assigned_matches"]
    for upcoming, overdue in (
        (details["upcoming_matches_next_first"], details["overdue_matches_without_result"]),
        (mine["upcoming_next_first"], mine["overdue_without_result"]),
    ):
        assert [m["venue"] for m in upcoming["items"]] == ["Court 3", "Court 1", "Court 0"]
        assert [m["venue"] for m in overdue["items"]] == ["Court 2"]
        assert overdue["items"][0]["status"] == "overdue, result missing"
    for section in (details, mine):
        assert section["next_match"]["venue"] == "Court 3" and section["next_match"]["kickoff_is_set"]


def test_there_is_no_next_match_when_all_are_overdue(db):
    t = cup(db)
    match(db, t, team(db, t, "A"), team(db, t, "B"), scheduled_at="2020-01-01T10:00+06:00")
    assert build(db, "viewer", tournament_id=t.id)["tournament"]["next_match"] == "none: no upcoming match"


def test_outcomes_name_the_winner_first_and_explain_a_tie_break(db):
    t = cup(db, fmt=TournamentFormat.knockout)
    a, b = team(db, t, "A"), team(db, t, "B")
    match(db, t, a, b, MatchStatus.completed, (1, 3))
    match(db, t, a, b, MatchStatus.completed, (2, 2), position=2, winner_team_id=b.id)
    items = build(db, "viewer", tournament_id=t.id)["tournament"]["results_latest_first"]["items"]
    assert [m["outcome"] for m in items] == ["B won a tie-break after 2-2", "B won 3-1"]


def test_missing_facts_are_said_in_words(db):
    t = cup(db)
    match(db, t, team(db, t, "A"), team(db, t, "B"))
    d = build(db, "viewer", tournament_id=t.id)["tournament"]
    assert (d["venue"], d["start_date"], d["champion"]) == ("not set", "not set", "not decided yet")
    assert (d["next_match"]["kickoff"], d["next_match"]["venue"]) == ("not set", "not set")


def test_the_bracket_says_who_is_through_and_who_is_out(db):
    t = cup(db, fmt=TournamentFormat.knockout)
    a, b, c, d = (team(db, t, n) for n in "ABCD")
    match(db, t, a, b, MatchStatus.completed, (1, 3), round_name="Semi-finals")
    match(db, t, c, d, position=2, round_name="Semi-finals")
    match(db, t, b, None, round=2, round_name="Final")
    bracket = build(db, "viewer", tournament_id=t.id)["tournament"]["bracket"]
    assert bracket["teams_that_reached"]["Final"]["items"] == ["B"] and len(bracket["teams_that_reached"]) == 1
    assert bracket["knocked_out"]["items"] == ["A"] and bracket["still_in"]["items"] == ["B", "C", "D"]


def test_no_private_data(db):
    t = cup(db)
    team(db, t, "Alpha")
    text = serialize_ai_context(build(db, "admin", tournament_id=t.id, categories=[
        "public_tournaments", "owned_tournaments", "assigned_scorer_matches"]))
    for secret in ("@t.dev", "Private review note", "password", '"id"', "captain"):
        assert secret not in text


def test_a_big_tournament_is_shortened_to_fit_and_says_so(db):
    t = cup(db, "বড় টুর্নামেন্ট " * 5, rules="নিয়ম " * 2000)
    teams = [team(db, t, f"{i:02} " + "দল" * 40) for i in range(32)]
    for i in range(31):
        match(db, t, teams[i], teams[i + 1], MatchStatus.completed, (i, 0), position=i)
        match(db, t, teams[i + 1], teams[i], round=2, position=i)
    context = build(db, "viewer", tournament_id=t.id)
    text = serialize_ai_context(context)
    assert len(text.encode()) <= context_service.MAX_CONTEXT_BYTES
    d = context["tournament"]
    assert d["rules_shortened"] and json.loads(text)["tournament"]["results_latest_first"]["total"] == 31
    for section in (d["results_latest_first"], d["upcoming_matches_next_first"], d["table"], d["teams"]):
        assert 0 < section["shown"] == len(section["items"]) < section["total"]


@pytest.mark.parametrize("bad", [
    {"categories": ["public_tournaments", "public_tournaments"]}, {"categories": ["organization_profiles"]},
    {"tournament_id": 0}, {"tournament_id": "1"}, {"user_id": 7},
])
def test_invalid_selections_are_refused(bad):
    with pytest.raises(ValidationError):
        AIContextSelection(**bad)
