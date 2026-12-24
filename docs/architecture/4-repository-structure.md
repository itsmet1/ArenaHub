# 4. Modular repository structure

One Git repository (a monorepo) holds the frontend, the backend, the media server configuration, tests
and documentation. Each part can be developed and run on its own, and code is split by **layer**
(backend) and by **feature** (frontend).

```
ArenaHub/
├── src/                        Frontend (React + TypeScript)
│   ├── main.tsx                routes; every page is loaded lazily
│   ├── App.tsx, components/    landing page
│   ├── lib/                    shared, UI-free code
│   │   ├── api.ts              typed REST client, sessions, token renewal
│   │   ├── auth.tsx            signed-in user (React context)
│   │   ├── realtime.ts         WebSocket client + useLiveTopics hook
│   │   ├── matchClock.ts       running match clock shown from the server's time
│   │   └── webrtc.ts           WHIP publish / WHEP play
│   ├── app/                    app shell and account features
│   │   ├── ui.tsx, kit.tsx     shared UI components (nav, buttons, fields, data loading)
│   │   ├── Gate.tsx            "sign in" / "not allowed" pages
│   │   ├── admin/              AdminTabs, AdminTournaments (moderation), AdminAudit, AuditList, HideControl
│   │   └── pages/              Login, Register, PasswordReset, Notifications, MyPlayer, AdminUsers
│   ├── tournaments/            FEATURE: tournaments, teams, fixtures, results
│   │   ├── BracketView, FixtureList, StandingsView, StatsView, ResultForm, CricketResultForm, OrganizerPanel,
│   │   │   FollowButton, …
│   │   ├── cricket.ts          overs and innings text for cricket
│   │   ├── groups.ts           knockout slot names ("Group A winner"), group round labels
│   │   ├── live/               live scoring: Timeline, ConfirmResult, CricketPad + cricketLive.ts, score helpers,
│   │   │                       offline event queue
│   │   └── pages/              TournamentList, TournamentDetail, TournamentForm, TeamForm, MyTeams, ScorerMatches,
│   │                           ScoreMatch (scorer console), MatchPage (public match page), Following
│   └── streaming/              FEATURE: live video
│       ├── Player.tsx, useBroadcast.ts
│       └── pages/              LiveHub, Watch, Studio, NewChannel
│
├── backend/                    API (Python, FastAPI)
│   ├── app/
│   │   ├── main.py             app setup: routers, CORS, background tasks
│   │   ├── config.py           settings from ARENAHUB_* environment variables
│   │   ├── database.py         engine and sessions
│   │   ├── models.py           DATA LAYER: SQLAlchemy tables
│   │   ├── schemas.py          request/response validation (Pydantic)
│   │   ├── security.py         password hashing, JWT, role guards
│   │   ├── realtime.py         WebSocket hub + database commit hooks
│   │   ├── routers/            HTTP LAYER: one module per resource
│   │   │   ├── auth.py, users.py, tournaments.py, teams.py, matches.py,
│   │   │   ├── notifications.py, channels.py, media_auth.py, ws.py,
│   │   │   ├── admin.py        moderation (hide / unhide) and the audit log
│   │   │   └── common.py       shared ownership helpers
│   │   ├── services/           BUSINESS LOGIC: no HTTP routing
│   │   │   ├── fixtures.py     knockout + round-robin generation, results, bracket advance
│   │   │   ├── standings.py    league table (net run rate for cricket)
│   │   │   ├── cricket.py      cricket results, ball checks, live and result text
│   │   │   ├── nrr.py          net run rate in balls
│   │   │   ├── groups.py       groups format: snake draw, knockout slots, filling them from the tables
│   │   │   ├── scoring.py      live scoring: start, events, undo, clock, finish; locking + versions
│   │   │   ├── sports.py       per-sport rules: allowed events, periods, how they score
│   │   │   ├── stats.py        top scorers and cards from match events
│   │   │   ├── sessions.py     refresh tokens, password resets
│   │   │   ├── audit.py, audit_query.py   writing and reading the audit log
│   │   │   ├── moderation.py   who may see a tournament (drafts and hidden ones)
│   │   │   ├── notifications.py  who is told: captains, followers (once each); the champion notice
│   │   │   ├── team_members.py, match_times.py, usernames.py
│   │   │   ├── rate_limit.py   sliding-window limiters (sign-in, sign-up, reset, writes)
│   │   │   ├── mailer.py
│   │   │   └── media.py        MediaMTX control-API client
│   │   ├── middleware.py       security headers, body-size cap, write limits (429), requests-in-flight cap
│   │   ├── seed.py, demo_users.py   demo data
│   │   ├── make_admin.py       the first admin on a new site (python -m app.make_admin <email>)
│   │   ├── export_openapi.py   writes docs/api/openapi.json
│   │   └── migrations.py       startup schema check
│   ├── alembic/versions/       database migrations 0001 … 0011
│   ├── Dockerfile, docker-entrypoint.sh   API image (migrates, then starts uvicorn)
│   └── tests/                  pytest, one file per feature area
│
├── media/mediamtx.yml          media server configuration (development)
├── deploy/                     production: README (how to deploy), Caddyfile, MediaMTX for Docker,
│                               settings example, smoke_test.py; nginx and MediaMTX examples without Docker
├── Dockerfile                  web image: builds the app, serves it with Caddy (HTTPS)
├── docker-compose.prod.yml     the production stack: db, api, mediamtx, web
├── e2e/                        Playwright browser tests (all roles, end to end)
│   ├── app.spec.ts             every role end to end, the case study run
│   └── a11y.spec.ts            accessibility (axe) and phone-width checks of 29 pages, keyboard-only run
├── loadtest/                   live_match.py: many viewers on one live match (see its README)
├── scripts/                    demo.mjs (pnpm demo: everything on a laptop for phones), demo-check.mjs
├── .github/workflows/ci.yml    CI: tests on PostgreSQL, migration check, build, browser tests, production containers
├── CHANGELOG.md                what each version added
└── docs/                       plan, design notes, this architecture folder,
                                USER_GUIDE.md (per role), api/ (overview + openapi.json), REPORT_OUTLINE.md, DEMO.md
```

## Backend layers

```mermaid
flowchart TB
    C["Client (browser, MediaMTX)"] --> R
    subgraph API["backend/app"]
        R["routers/<br/>HTTP + WebSocket endpoints,<br/>permission checks"]
        SC["schemas.py<br/>input validation, output shapes"]
        SE["security.py<br/>who is calling, which role"]
        SV["services/<br/>business rules"]
        MD["models.py<br/>tables"]
        RT["realtime.py<br/>change signals"]
    end
    DB[("PostgreSQL")]
    R --> SC
    R --> SE
    R --> SV
    R --> MD
    SV --> MD
    MD --> DB
    MD -. commit hooks .-> RT
```

Dependency rule: arrows point downward only. Routers may use services and models; services never import
routers; models import nothing from the layers above. The code follows this rule today (checked with
`grep`: no service imports a router, the models import no service or router).

| Layer | Responsibility | Example |
|---|---|---|
| Routers | URL, HTTP method, who may call, status codes | `POST /matches/{id}/result` allows the organizer or the assigned scorer |
| Schemas | validate input, shape output | `ResultIn`: scores ≥ 0; `MatchUpdate`: kick-off must have a UTC offset |
| Services | rules that don't depend on HTTP | `record_result`: winner, bracket advance, tournament completion |
| Models | tables and relationships | `Match.next_match_id` |
| Migrations | versioned schema changes | `0006_live_scoring` |

## Frontend modules

```mermaid
flowchart LR
    MAIN["main.tsx<br/>routes"] --> APP["app/<br/>shell, auth pages, notifications, admin"]
    MAIN --> TOUR["tournaments/<br/>feature"]
    MAIN --> STR["streaming/<br/>feature"]
    APP --> LIB["lib/<br/>api · auth · realtime · webrtc"]
    TOUR --> APP
    TOUR --> LIB
    STR --> APP
    STR --> LIB
```

- **Feature modules** (`tournaments/`, `streaming/`) hold everything for one area: pages and components.
  They don't import each other; shared parts live in `app/` (UI) or `lib/` (logic).
- **`lib/`** has no UI and no page imports, so it can be tested and reused on its own.
- Pages are **lazy-loaded** in `main.tsx`, so visitors download only the parts they open.

## Benefits of this structure

| Property | How the structure provides it |
|---|---|
| Separation of concerns | HTTP, business rules and storage are in different layers |
| Team work in parallel | one router/service/page set per feature; few merge conflicts |
| Testability | services are tested without HTTP; one test file per feature; browser tests cover the whole flow |
| Replaceable parts | SQLite ↔ PostgreSQL through the ORM; Vite ↔ nginx in front; media server behind a small client |
| Safe schema evolution | every change is a reviewed Alembic migration; CI checks models and migrations match |

## Adding a feature (how match events were added in Sprint 4)

1. `models.py`: the `MatchEvent` table; migration `alembic/versions/0006_live_scoring.py`.
2. `schemas.py`: `EventIn`, `EventOut`, `MatchLive`.
3. `services/`: `sports.py` (what each sport allows) and `scoring.py` (a goal updates the score).
4. `routers/matches.py`: `/matches/{id}/start`, `/events`, `/undo`, `/clock`, `/finish`, `/confirm`, with permission checks.
5. `realtime.py`: a match change signals `match:<id>`, its tournament and linked channels.
6. Frontend: `lib/api.ts` (`matchesApi`) → `tournaments/live/` + `ScoreMatch`, `MatchPage` → routes in `main.tsx`.
7. Tests: `backend/tests/test_live_scoring.py`, `test_live_realtime.py`, and browser tests in `e2e/app.spec.ts`.
