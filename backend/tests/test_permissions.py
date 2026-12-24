"""Sprint 6 step 2: who may call what. Every endpoint, called as every kind of user.

One table (ENDPOINTS) says, for each endpoint, who is allowed. Each test then
  1. calls it as every actor who is NOT allowed, in one shared world, checks the status code, and
     checks that the database is exactly as it was (a refused request changes nothing, not even
     the audit log or a notification), and
  2. calls it as every actor who IS allowed, each in a fresh world, and expects a 2xx.
A second pair of tests repeats the calls against a hidden tournament and a draft one: anyone who
may not see them must get exactly the answer they'd get for a tournament that doesn't exist.
`test_every_endpoint_is_in_the_table` fails when a new endpoint is added without a row here.
"""
import itertools
from dataclasses import dataclass, field
from typing import Callable

import pytest
from conftest import TestSession, engine, login, make_user, players
from sqlalchemy import select, text
from test_streaming import FakeMedia

from app.config import Settings
from app.database import Base
from app.main import app
from app.models import Match, Notification, Player, Role, Team, User
from app.routers import ai as ai_router
from app.services.ai import ChatResponse
from app.services.media import get_media
from app.services.rate_limit import ALL_LIMITERS

API = "/api/v1"
ACTORS = ["guest", "disabled", "viewer", "player", "cap1", "cap4", "scorer", "scorer2", "org", "org2", "admin"]
SIGNED_IN = set(ACTORS) - {"guest", "disabled"}  # "disabled": a valid token of a disabled account
PUBLIC = set(ACTORS)  # reading public data: signed in or not (a dead token reads as a visitor)
OWNER = {"org", "admin"}  # tournament T and T2 belong to org; admins may do what organizers do
SCORERS = {"scorer", "org", "admin"}  # the match's assigned scorer, its organizer, admins
_emails = itertools.count()


# ---------- the world every call runs in ----------

def build_world(client) -> dict:
    """Users of every kind, and:
    T  (org): league, cap1 and cap2 approved, fixtures made; match M is scored by `scorer`;
              a stream (owned by `scorer`) shows M. cap1 has a notification.
    T2 (org): registration open; cap4 registered a pending team that invites `player`.
    T3 (org): a draft.
    """
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    for limiter in ALL_LIMITERS:
        limiter.reset()
    roles = {"admin": Role.admin, "org": Role.organizer, "org2": Role.organizer, "scorer": Role.scorer,
             "scorer2": Role.scorer, "viewer": Role.viewer, "player": Role.player, "disabled": Role.viewer,
             "cap1": Role.captain, "cap2": Role.captain, "cap4": Role.captain}
    for name, role in roles.items():
        make_user(f"{name}@t.dev", role)
    h = {name: login(client, f"{name}@t.dev") for name in roles}
    h["guest"] = {}
    db = TestSession()
    db.execute(text("UPDATE users SET is_active = false WHERE email = 'disabled@t.dev'"))
    ids = {u.email.split("@")[0]: u.id for u in db.scalars(select(User))}
    db.commit()
    db.close()

    def ok(r, code=200):
        assert r.status_code == code, r.text
        return r.json() if r.content else None

    body = {"sport": "football", "format": "knockout", "max_teams": 8, "min_squad": 2, "max_squad": 10}
    t = ok(client.post(f"{API}/tournaments", json={"name": "Cup T", **body, "format": "league"},
                       headers=h["org"]), 201)["id"]
    ok(client.patch(f"{API}/tournaments/{t}/status", json={"status": "registration_open"}, headers=h["org"]))
    teams = []
    for cap in ("cap1", "cap2"):
        team = ok(client.post(f"{API}/tournaments/{t}/teams", json={"name": f"Team {cap}", "players": players(2)},
                              headers=h[cap]), 201)
        ok(client.post(f"{API}/teams/{team['id']}/review", json={"decision": "approved"}, headers=h["org"]))
        teams.append(team["id"])
    ok(client.patch(f"{API}/tournaments/{t}/status", json={"status": "registration_closed"}, headers=h["org"]))
    m = ok(client.post(f"{API}/tournaments/{t}/fixtures", json={}, headers=h["org"]), 201)[0]["id"]
    ok(client.patch(f"{API}/matches/{m}", json={"scorer_id": ids["scorer"]}, headers=h["org"]))
    ch = ok(client.post(f"{API}/channels", json={"title": "Final stream", "match_id": m}, headers=h["scorer"]),
            201)["channel"]["slug"]

    t2 = ok(client.post(f"{API}/tournaments", json={"name": "Cup T2", **body}, headers=h["org"]), 201)["id"]
    ok(client.patch(f"{API}/tournaments/{t2}/status", json={"status": "registration_open"}, headers=h["org"]))
    team4 = ok(client.post(f"{API}/tournaments/{t2}/teams",
                           json={"name": "Team cap4", "players": [{"username": "player"}, {"name": "Sam"}]},
                           headers=h["cap4"]), 201)["id"]
    t3 = ok(client.post(f"{API}/tournaments", json={"name": "Cup T3", **body}, headers=h["org"]), 201)["id"]

    db = TestSession()
    inv = db.scalar(select(Player.id).where(Player.team_id == team4, Player.user_id == ids["player"]))
    note = db.scalar(select(Notification.id).where(Notification.user_id == ids["cap1"]))
    home = db.get(Match, m).home_team_id
    db.close()
    assert inv and note
    return {"h": h, "ids": ids, "t": t, "t2": t2, "t3": t3, "m": m, "home": home, "team1": teams[0],
            "team4": team4, "inv": inv, "note": note, "ch": ch, "target": ids["viewer"]}


# Steps some endpoints need first (as the organizer): each returns extra values for the path.
def start(c, w):
    r = c.post(f"{API}/matches/{w['m']}/start", headers=w["h"]["org"])
    assert r.status_code == 200, r.text


def start_and_score(c, w):
    start(c, w)
    r = c.post(f"{API}/matches/{w['m']}/events", json={"kind": "goal", "team_id": w["home"], "minute": 5},
               headers=w["h"]["org"])
    assert r.status_code == 201, r.text
    w["event"] = r.json()["events"][-1]["id"]


def finished(c, w):
    start_and_score(c, w)
    r = c.post(f"{API}/matches/{w['m']}/finish", headers=w["h"]["org"])
    assert r.status_code == 200, r.text


def no_fixtures(c, w):
    r = c.delete(f"{API}/tournaments/{w['t']}/fixtures", headers=w["h"]["org"])
    assert r.status_code == 204, r.text


def hidden(c, w):
    r = c.post(f"{API}/admin/tournaments/{w['t']}/hide", json={"reason": "Spam tournament"}, headers=w["h"]["admin"])
    assert r.status_code == 200, r.text


@dataclass
class Endpoint:
    method: str
    path: str  # as in the OpenAPI schema
    allowed: set[str]
    denied: int = 403  # for signed-in actors who aren't allowed (guests and disabled accounts get 401)
    body: dict | Callable[[dict], dict] | None = None
    query: str = ""
    ids: dict[str, str] = field(default_factory=dict)  # path parameter -> world key, beyond the defaults
    prep: Callable | None = None
    expect: dict[str, int] = field(default_factory=dict)  # a different answer for one actor (not a permission rule)

    @property
    def public(self) -> bool:
        return "guest" in self.allowed

    def url(self, w: dict, override: dict | None = None) -> str:
        keys = {"tournament_id": "t", "match_id": "m", "team_id": "team4", "player_id": "inv",
                "notification_id": "note", "slug": "ch", "user_id": "target", "event_id": "event", **self.ids}
        values = {param: w[key] for param, key in keys.items() if key in w}
        values.update(override or {})
        return API + self.path.format(**values) + (f"?{self.query}" if self.query else "")

    def call(self, client, w: dict, actor: str, override: dict | None = None):
        body = self.body(w) if callable(self.body) else self.body
        kwargs = {"headers": w["h"][actor]}
        if body is not None:
            kwargs["json"] = body
        return client.request(self.method, self.url(w, override), **kwargs)

    def expected_denial(self, actor: str) -> int:
        if actor in self.expect:
            return self.expect[actor]
        return 401 if actor in ("guest", "disabled") else self.denied

    def __str__(self):
        return f"{self.method} {self.path}{'?' + self.query if self.query else ''}"


def new_account(_w):
    n = next(_emails)
    return {"name": "New Person", "username": f"new_person{n}", "email": f"new{n}@t.dev", "password": "secret12"}


ENDPOINTS = [
    Endpoint("GET", "/health", PUBLIC),
    # auth (sign-in itself is open to everyone; its own limits are tested in test_sessions.py)
    Endpoint("POST", "/auth/register", PUBLIC, body=new_account),
    Endpoint("POST", "/auth/login", PUBLIC, body={"email": "viewer@t.dev", "password": "secret1"}),
    Endpoint("POST", "/auth/logout", PUBLIC),
    Endpoint("POST", "/auth/forgot-password", PUBLIC, body={"email": "viewer@t.dev"}),
    Endpoint("GET", "/auth/me", SIGNED_IN),
    # users
    Endpoint("GET", "/users/lookup", {"cap1", "cap4", "admin"}, query="username=ca"),
    Endpoint("GET", "/users", {"org", "org2", "admin"}, query="role=scorer"),
    Endpoint("GET", "/users", {"admin"}),  # organizers may list scorers only
    Endpoint("PATCH", "/users/{user_id}/role", {"admin"}, body={"role": "scorer"}),
    Endpoint("PATCH", "/users/{user_id}/active", {"admin"}, query="active=false"),
    # tournaments
    Endpoint("GET", "/tournaments", PUBLIC),
    Endpoint("GET", "/tournaments", SIGNED_IN, query="following=true"),
    Endpoint("POST", "/tournaments", {"org", "org2", "admin"},
             body={"name": "New Cup", "sport": "football", "format": "league", "max_teams": 8}),
    Endpoint("GET", "/tournaments/{tournament_id}", PUBLIC),
    Endpoint("PATCH", "/tournaments/{tournament_id}", OWNER, body={"venue": "Main field"}),
    # only drafts can be deleted, and to anyone but its organizer a draft doesn't exist
    Endpoint("DELETE", "/tournaments/{tournament_id}", OWNER, ids={"tournament_id": "t3"}, denied=404),
    Endpoint("PATCH", "/tournaments/{tournament_id}/status", OWNER, body={"status": "registration_closed"},
             ids={"tournament_id": "t2"}),
    Endpoint("PUT", "/tournaments/{tournament_id}/follow", SIGNED_IN),
    Endpoint("DELETE", "/tournaments/{tournament_id}/follow", SIGNED_IN),
    Endpoint("GET", "/tournaments/{tournament_id}/teams", PUBLIC),
    Endpoint("POST", "/tournaments/{tournament_id}/teams", {"cap1", "cap4", "admin"}, ids={"tournament_id": "t2"},
             body={"name": "Late Team", "players": players(2)}, expect={"cap4": 409}),  # cap4 already entered
    Endpoint("POST", "/tournaments/{tournament_id}/fixtures", OWNER, body={}, prep=no_fixtures),
    Endpoint("DELETE", "/tournaments/{tournament_id}/fixtures", OWNER),
    Endpoint("GET", "/tournaments/{tournament_id}/matches", PUBLIC),
    Endpoint("GET", "/tournaments/{tournament_id}/stats", PUBLIC),
    Endpoint("GET", "/tournaments/{tournament_id}/standings", PUBLIC),
    Endpoint("GET", "/tournaments/{tournament_id}/audit-log", OWNER),
    # teams
    Endpoint("GET", "/teams/mine", {"cap1", "cap4", "admin"}),
    Endpoint("GET", "/teams/memberships", {"player", "admin"}),
    Endpoint("POST", "/teams", {"cap1", "cap4", "admin"}, body={"name": "Reusable", "players": players(2)}),
    Endpoint("GET", "/teams/{team_id}", PUBLIC, ids={"team_id": "team1"}),
    Endpoint("PUT", "/teams/{team_id}", {"cap4"}, body={"name": "Team cap4", "players": players(2)}),
    Endpoint("DELETE", "/teams/{team_id}", {"cap4", "org", "admin"}),
    Endpoint("POST", "/teams/{team_id}/review", OWNER, body={"decision": "approved"}),
    # only the invited user may answer an invitation; to anyone else it doesn't exist
    Endpoint("POST", "/teams/invitations/{player_id}/accept", {"player"}, denied=404),
    Endpoint("POST", "/teams/invitations/{player_id}/decline", {"player"}, denied=404),
    # matches
    Endpoint("GET", "/matches/player-schedule", {"player", "admin"}),
    Endpoint("GET", "/matches/assigned", {"scorer", "scorer2", "admin"}),
    Endpoint("GET", "/matches/{match_id}", PUBLIC),
    Endpoint("PATCH", "/matches/{match_id}", OWNER, body={"venue": "Court 2"}),
    Endpoint("POST", "/matches/{match_id}/result", SCORERS, body={"home_score": 2, "away_score": 1}),
    Endpoint("POST", "/matches/{match_id}/start", SCORERS),
    Endpoint("POST", "/matches/{match_id}/events", SCORERS, prep=start,
             body=lambda w: {"kind": "yellow", "team_id": w["home"], "minute": 7}),
    Endpoint("POST", "/matches/{match_id}/events/{event_id}/undo", SCORERS, prep=start_and_score),
    Endpoint("POST", "/matches/{match_id}/clock", SCORERS, prep=start, body={"action": "start"}),
    Endpoint("POST", "/matches/{match_id}/finish", SCORERS, prep=start_and_score),
    Endpoint("POST", "/matches/{match_id}/confirm", OWNER, prep=finished),
    # notifications: your own only
    Endpoint("GET", "/notifications", SIGNED_IN),
    Endpoint("GET", "/notifications/unread-count", SIGNED_IN),
    Endpoint("POST", "/notifications/read-all", SIGNED_IN),
    Endpoint("POST", "/notifications/{notification_id}/read", {"cap1"}, denied=404),
    # streams (the stream belongs to `scorer` and shows match M of org's tournament)
    Endpoint("GET", "/channels", PUBLIC),
    Endpoint("POST", "/channels", {"org", "org2", "scorer", "scorer2", "admin"}, body={"title": "Another stream"}),
    Endpoint("GET", "/channels/linkable-matches", {"org", "org2", "scorer", "scorer2", "admin"}),
    Endpoint("GET", "/channels/{slug}", PUBLIC),
    Endpoint("PATCH", "/channels/{slug}", {"scorer", "admin"}, body={"title": "Renamed stream"}),
    Endpoint("DELETE", "/channels/{slug}", {"scorer", "admin"}),
    Endpoint("GET", "/channels/{slug}/ingest", {"scorer", "admin"}),
    Endpoint("POST", "/channels/{slug}/rotate-key", {"scorer", "admin"}),
    Endpoint("POST", "/channels/{slug}/stop", {"scorer", "org", "admin"}),
    Endpoint("POST", "/channels/{slug}/resume", {"scorer", "admin"}),
    Endpoint("GET", "/channels/{slug}/recordings", PUBLIC),
    # AI assistant (the model is a stand-in, see the ai fixture)
    Endpoint("GET", "/ai/status", SIGNED_IN),
    Endpoint("POST", "/ai/chat", SIGNED_IN, body=lambda w: {"message": "Hi", "context": {"tournament_id": w["t"]}}),
    # admin
    Endpoint("GET", "/admin/tournaments", {"admin"}),
    Endpoint("GET", "/admin/audit-log", {"admin"}),
    Endpoint("POST", "/admin/tournaments/{tournament_id}/hide", {"admin"}, body={"reason": "Spam tournament"}),
    Endpoint("POST", "/admin/tournaments/{tournament_id}/unhide", {"admin"}, prep=hidden),
]

# Not in the table, and where they are tested instead.
COVERED_ELSEWHERE = {
    ("POST", "/auth/refresh"): "needs the refresh cookie, not a token: test_sessions.py",
    ("POST", "/auth/reset-password"): "needs an emailed reset token: test_sessions.py",
}


# ---------- helpers ----------

@pytest.fixture(autouse=True)
def media():
    app.dependency_overrides[get_media] = lambda: FakeMedia()
    yield
    app.dependency_overrides.pop(get_media, None)


@pytest.fixture(autouse=True)
def ai(monkeypatch):
    class StandIn:
        async def chat(self, _request):
            return ChatResponse(model="stand-in", content="Hello")

    monkeypatch.setattr(ai_router, "get_settings", lambda: Settings(_env_file=None, ai_enabled=True))
    monkeypatch.setattr(ai_router, "create_ai_provider", lambda _settings: StandIn())


def snapshot() -> dict:
    """Every row of every table."""
    with engine.connect() as conn:
        return {table.name: sorted(map(repr, conn.execute(table.select()).all())) for table in Base.metadata.sorted_tables}


def changes(before: dict, after: dict) -> list[str]:
    return [name for name in before if before[name] != after[name]]


def world_for(client, ep: Endpoint) -> dict:
    w = build_world(client)
    if ep.prep:
        ep.prep(client, w)
    return w


# ---------- the tests ----------

def test_every_endpoint_is_in_the_table():
    schema = {(method.upper(), path.removeprefix(API))
              for path, ops in app.openapi()["paths"].items() for method in ops}
    table = {(ep.method, ep.path) for ep in ENDPOINTS}
    assert not schema - table - COVERED_ELSEWHERE.keys(), "add these endpoints to ENDPOINTS"
    assert not table - schema, "these endpoints no longer exist"
    assert all(ep.allowed <= set(ACTORS) for ep in ENDPOINTS)


@pytest.mark.parametrize("ep", ENDPOINTS, ids=str)
def test_refused_callers_get_the_right_answer_and_change_nothing(client, ep):
    w = world_for(client, ep)
    before = snapshot()
    got = {actor: ep.call(client, w, actor).status_code for actor in ACTORS if actor not in ep.allowed}
    got.update({actor: ep.call(client, w, actor).status_code for actor in ep.expect})
    want = {actor: ep.expected_denial(actor) for actor in got}
    assert got == want
    assert not changes(before, snapshot()), "a refused request changed the database"


@pytest.mark.parametrize("ep", ENDPOINTS, ids=str)
def test_allowed_callers_succeed(client, ep):
    for actor in sorted(ep.allowed - ep.expect.keys()):
        w = world_for(client, ep)
        r = ep.call(client, w, actor)
        assert 200 <= r.status_code < 300, f"{actor}: {r.status_code} {r.text}"


# A hidden tournament (and a draft) must look exactly like one that doesn't exist to anyone who
# may not see it: same status code as for a made-up id, and nothing changes.
MISSING = 999_999
ABOUT_T = [ep for ep in ENDPOINTS if not ep.path.startswith("/admin")
           and ("{match_id}" in ep.path or ("{tournament_id}" in ep.path and "tournament_id" not in ep.ids))]
ABOUT_T_ONLY = [ep for ep in ABOUT_T if "{tournament_id}" in ep.path]
OUTSIDERS = [a for a in ACTORS if a not in OWNER]


def assert_looks_missing(client, w, ep, param: str):
    before = snapshot()
    for actor in OUTSIDERS:
        real = ep.call(client, w, actor).status_code
        made_up = ep.call(client, w, actor, override={param: MISSING}).status_code
        assert real == made_up, f"{actor}: {real} for the real one, {made_up} for a made-up id"
    assert not changes(before, snapshot()), "a refused request changed the database"


@pytest.mark.parametrize("ep", ABOUT_T, ids=str)
def test_a_hidden_tournament_looks_like_it_does_not_exist(client, ep):
    w = world_for(client, ep)
    hidden(client, w)
    assert_looks_missing(client, w, ep, "match_id" if "{match_id}" in ep.path else "tournament_id")


@pytest.mark.parametrize("ep", ABOUT_T_ONLY, ids=str)
def test_a_draft_looks_like_it_does_not_exist(client, ep):
    w = build_world(client)
    w["t"] = w["t3"]
    assert_looks_missing(client, w, ep, "tournament_id")


@pytest.mark.parametrize("ep", [ep for ep in ABOUT_T if ep.method != "GET" and not ep.path.endswith("/follow")],
                         ids=str)
def test_the_organizer_and_admins_still_manage_a_hidden_tournament(client, ep):
    for actor in sorted(OWNER & ep.allowed):
        w = world_for(client, ep)
        hidden(client, w)
        r = ep.call(client, w, actor)
        assert 200 <= r.status_code < 300, f"{actor}: {r.status_code} {r.text}"


def test_a_hidden_tournaments_match_cannot_be_found_to_put_on_a_stream(client):
    w = build_world(client)
    hidden(client, w)
    for actor in ("scorer", "scorer2", "org2"):
        for match_id in (w["m"], MISSING):
            r = client.post(f"{API}/channels", json={"title": "Sneaky stream", "match_id": match_id},
                            headers=w["h"][actor])
            assert r.status_code == 404, (actor, match_id, r.text)
    # Linking an existing stream to it afterwards fails the same way.
    r = client.post(f"{API}/channels", json={"title": "Plain stream"}, headers=w["h"]["scorer"])
    slug = r.json()["channel"]["slug"]
    for match_id in (w["m"], MISSING):
        r = client.patch(f"{API}/channels/{slug}", json={"match_id": match_id}, headers=w["h"]["scorer"])
        assert r.status_code == 404, (match_id, r.text)
