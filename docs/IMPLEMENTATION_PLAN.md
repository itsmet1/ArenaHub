# ArenaHub — Implementation Plan

> One platform that runs a sports or esports tournament from registration to the final result:
> teams, fixtures, brackets, live scores, standings and linked live streams.

This plan turns the current landing page (`src/`) into the working product it describes.
It is derived from the landing page content (Roles, Workflow, Bracket, Matchday, Table, On Air, Signals, Case Study, Stack, Roadmap).

---

## 0. Where we are today (updated December 2026)

All six sprints are done and version 1.0.0 is released ([`CHANGELOG.md`](../CHANGELOG.md)). Sprint 6 hardened it (security, permission tests, a load test, accessibility) and added the deployment kit and the final documentation. The final demo runs from a laptop ([`DEMO.md`](DEMO.md)), because there's no server or domain. The deployment kit is ready for when there is. The stretch goal, a read-only AI helper, was added after 1.0.0.
How to run everything: [`README.md`](../README.md).

| Area | Status |
|---|---|
| Landing page (React 19 + Vite 8 + Tailwind 4 + Motion) | ✅ Done |
| Routing, auth (15-min access token + rotating refresh cookie, password reset, login rate limits), API client | ✅ Done |
| Backend (FastAPI, SQLAlchemy, Alembic; SQLite or PostgreSQL) | ✅ Done |
| Tournaments, reusable teams & invitations, registration review, fixtures (knockout, league), results, standings | ✅ Done |
| Notifications and page updates pushed over WebSockets (`/api/v1/ws`) | ✅ Done (in-process hub; Redis only needed for several API servers) |
| Native streaming (MediaMTX), streams linked to fixtures, HTTPS dev mode for phone cameras | ✅ Done |
| Role pages: organizer, captain, player, scorer, admin users | ✅ Done |
| Tests: pytest (SQLite + PostgreSQL), Playwright e2e, GitHub Actions CI | ✅ Done |
| Live scoring events (goals, cards, timeline), scorer console with offline queue, match page, overlay driven by events, confirm & stop stream, tournament stats | ✅ Done (Sprint 4) |
| Cricket: overs per innings, scorecard results, net run rate table, live ball-by-ball scoring, overlay | ✅ Done (Sprint 5) |
| Groups + knockout: snake draw, group tables, bracket filled from the groups | ✅ Done (Sprint 5) |
| Follow tournaments: Follow button, Following page, followers told of fixtures, live matches, results and the champion | ✅ Done (Sprint 5) |
| Tournament moderation (hide / unhide with a reason) & audit log (admin page, organizer History) | ✅ Done (Sprint 5) |
| Hardening: security pass, permission matrix, load test, accessibility and phone QA | ✅ Done (Sprint 6) |
| Deployment kit: Docker Compose, automatic HTTPS, smoke test in CI ([`deploy/README.md`](../deploy/README.md)) | ✅ Done (Sprint 6); not hosted: the demo runs from a laptop ([`DEMO.md`](DEMO.md)) |
| Docs: [user guide](USER_GUIDE.md), [API overview](api/README.md) + [OpenAPI](api/openapi.json), [report and presentation outline](REPORT_OUTLINE.md), [changelog](../CHANGELOG.md) | ✅ Done (Sprint 6) |

---

## 1. Scope

### 1.1 MVP (must ship this trimester)
1. User accounts & 5 roles (Admin, Organizer, Team Captain, Scorer, Viewer)
2. Tournament creation (sport, format, dates, team limits, rules)
3. Team registration with squad list
4. Team approval (accept / reject / request changes)
5. Fixture generation (knockout, league, groups → knockout)
6. Live score updates by assigned scorer, pushed in real time
7. Native live video streaming (browser + OBS ingest, WebRTC/HLS playback, replays)
8. Results, bracket advancement, standings & basic stats
9. In-app notifications (team approved, fixture published, time changed, result available)

### 1.2 Supported sports in MVP
| Sport | Scoring model | Events |
|---|---|---|
| Football | Goals; draws allowed in league; knockout tiebreak = ET + penalties | goal, own_goal, yellow, red, sub, period_start/end, penalty_shootout |
| Esports (e.g. Valorant) | Best-of-N maps (BO1/BO3/BO5); map score (13–9) | map_start, map_result, match_end |
| Cricket (simplified) | Runs/wickets/overs per innings; no ball-by-ball in MVP | innings_start, innings_update(runs, wkts, overs), innings_end |

Sport logic is isolated behind a **sport rules module** so new sports are plug-ins, not rewrites.

### 1.3 Out of scope (Roadmap "Later")
Player tracking, ball tracking, automatic highlights, video analytics, self-hosted video, payments.

### 1.4 Stretch (only if MVP is done)
AI helper (read-only Q&A, match recaps, social captions, announcement drafts), email notifications, cricket ball-by-ball (done in Sprint 5), public tournament discovery/search, CSV export.

---

## 2. Architecture

```
 Browser (React + TS)
   │  REST (JSON, JWT)            WebSocket (/ws/matches/{id}, /ws/me)
   ▼                                   ▲
 FastAPI ── SQLAlchemy ──► PostgreSQL  │
   │                                   │
   └── publish ──► Redis Pub/Sub ──────┘  (every API instance subscribes and fans out)

 OBS / browser ──RTMP·WHIP·SRT──► MediaMTX ──WebRTC·LL-HLS──► ArenaHub match page (+ recordings)
```

**Key rules**
- PostgreSQL is the source of truth. Redis is only a message bus (and optional cache).
- Every score change is written to the DB **first**, then published to Redis channel `match:{id}`.
- WebSocket clients receive a full snapshot on connect, then incremental events with a monotonically increasing `seq` so they can detect gaps and re-fetch.
- Permissions are enforced in the backend (dependency-injected guards), never only in the UI.
- Video is self-hosted on MediaMTX; the API only authorises publishers and reads status (§5.6).

### 2.1 Tech choices
| Layer | Choice | Notes |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind 4, Motion (existing) | keep design language of landing page |
| Routing | React Router v7 | |
| Server state | TanStack Query | caching, refetch, optimistic updates |
| Forms | React Hook Form + Zod | Zod schemas mirror backend Pydantic |
| Backend | Python 3.12, FastAPI, Pydantic v2 | |
| ORM / migrations | SQLAlchemy 2.0 (async) + Alembic | |
| DB | PostgreSQL 16 | |
| Realtime | FastAPI WebSockets + Redis 7 Pub/Sub | |
| Auth | JWT access (15 min) + refresh token (httpOnly cookie, 7 days), Argon2 password hash | |
| Testing | pytest + httpx, Vitest + Testing Library, Playwright (E2E) | |
| Dev env | Docker Compose (api, db, redis), pnpm for web | |
| CI | GitHub Actions | lint, typecheck, tests, build |

### 2.2 Repository layout (target)
Keep the frontend at the root to avoid churn; add a `backend/` folder.

```
ArenaHub/
├── src/                      # React app
│   ├── landing/              # existing landing components moved here
│   ├── app/                  # router, layouts, providers
│   ├── features/
│   │   ├── auth/
│   │   ├── tournaments/
│   │   ├── teams/
│   │   ├── fixtures/
│   │   ├── matches/          # scoreboard, scorer console, stream embed
│   │   ├── standings/
│   │   ├── notifications/
│   │   └── admin/
│   ├── components/ui/        # shared buttons, inputs, tables, dialogs
│   ├── lib/                  # api client, ws client, utils
│   └── types/                # generated API types
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/             # config, security, deps, permissions
│   │   ├── db/               # session, base, models/
│   │   ├── schemas/          # Pydantic
│   │   ├── api/v1/           # routers per resource
│   │   ├── services/         # business logic (fixtures, standings, scoring)
│   │   ├── sports/           # football.py, esports.py, cricket.py, base.py
│   │   ├── realtime/         # ws manager, redis pubsub
│   │   └── notifications/
│   ├── alembic/
│   ├── tests/
│   └── pyproject.toml
├── docker-compose.yml
├── docs/
└── .github/workflows/ci.yml
```

---

## 3. Roles & permissions

| Action | Admin | Organizer | Captain | Scorer | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| Approve organizer accounts | ✅ | | | | |
| Manage all users / platform settings | ✅ | | | | |
| Moderate (hide/unhide; built without archive) any tournament | ✅ | | | | |
| Create tournament | | ✅* | | | |
| Edit own tournament, open/close registration | ✅ | ✅ own | | | |
| Approve / reject teams | ✅ | ✅ own | | | |
| Generate / edit fixtures, reschedule | ✅ | ✅ own | | | |
| Assign scorers to matches | ✅ | ✅ own | | | |
| Attach stream link | ✅ | ✅ own | | | |
| Confirm / correct final result | ✅ | ✅ own | | | |
| Register team, manage squad | | | ✅ own team | | |
| Start/end match, push score events | ✅ | ✅ own | | ✅ assigned only | |
| View public tournaments, scores, streams, standings | ✅ | ✅ | ✅ | ✅ | ✅ (incl. anonymous) |

\* Organizer accounts require Admin approval (`organizer_status = approved`).

**Model**: a user has one global role (`admin` | `organizer` | `user`). Captain and Scorer are **contextual** — derived from `teams.captain_id` and `match_scorers`. This lets one person be a captain in one tournament and a scorer in another.

Backend guards (FastAPI dependencies):
- `require_admin`
- `require_tournament_owner(tournament_id)` (owner or admin)
- `require_team_captain(team_id)`
- `require_match_scorer(match_id)` (assigned scorer, tournament owner, or admin)

---

## 4. Data model (PostgreSQL)

```
users(id, email UNIQUE, password_hash, display_name, role ENUM(admin,organizer,user),
      organizer_status ENUM(none,pending,approved,rejected), is_active, created_at)

organizations(id, name, slug UNIQUE, owner_id→users, created_at)            -- e.g. "UIU Sports Club"
organization_members(org_id, user_id, role ENUM(owner,organizer))

tournaments(id, org_id→organizations NULL, owner_id→users, name, slug UNIQUE,
      sport ENUM(football,esports,cricket), game_title NULL,               -- "Valorant"
      format ENUM(knockout,league,groups_knockout),
      status ENUM(draft,registration_open,registration_closed,in_progress,completed,archived),
      starts_on, ends_on, min_teams, max_teams, min_squad, max_squad,
      rules_text, settings JSONB,                                          -- points per win, best_of, legs, etc.
      is_public, created_at, updated_at)

teams(id, tournament_id→tournaments, name, short_name, logo_url, captain_id→users,
      status ENUM(pending,approved,rejected,changes_requested,withdrawn),
      review_note, seed NULL, group_label NULL, created_at)
      UNIQUE(tournament_id, name)

players(id, team_id→teams, full_name, jersey_no NULL, in_game_name NULL, student_id NULL, position NULL)

stages(id, tournament_id, kind ENUM(group,league,knockout), name, order_index)

matches(id, tournament_id, stage_id, round_no, match_no, group_label NULL,
      home_team_id NULL, away_team_id NULL,                                -- NULL until bracket feeds it
      next_match_id NULL, next_slot ENUM(home,away) NULL,                  -- bracket links
      scheduled_at, venue, status ENUM(scheduled,live,paused,finished,confirmed,postponed,cancelled,walkover),
      home_score, away_score, winner_team_id NULL,
      score_detail JSONB,                                                  -- maps / innings / penalties
      stream_provider ENUM(youtube,twitch) NULL, stream_url NULL,
      started_at, ended_at, seq INT DEFAULT 0, version INT)

match_scorers(match_id, user_id, assigned_by, assigned_at)  PK(match_id,user_id)

match_events(id, match_id, seq, type, team_id NULL, player_id NULL, minute NULL,
      payload JSONB, created_by, created_at, voided_by NULL, voided_at NULL)
      UNIQUE(match_id, seq)

standings(tournament_id, stage_id, group_label, team_id, played, won, drawn, lost,
      gf, ga, points, rank, form TEXT)                                     -- materialised, recomputed

notifications(id, user_id, kind ENUM(team_approved,team_rejected,fixture_published,
      time_changed,result_available,scorer_assigned,organizer_approved), title, body,
      link, read_at NULL, created_at)

audit_log(id, actor_id, action, entity, entity_id, before JSONB, after JSONB, created_at)
refresh_tokens(id, user_id, token_hash, expires_at, revoked_at)
```

Notes
- `match_events` is append-only. Corrections = void + new event (keeps history; required for trust in scores).
- `matches.home_score/away_score` is a cached projection of events, updated in the same transaction.
- `standings` is recomputed from confirmed matches (cheap at our scale; deterministic and testable).
- Optimistic locking via `matches.version` prevents two scorers clobbering each other.

> **As built (moderation and audit).** `audit_log(id, actor_id, action, entity, entity_id, tournament_id,
> summary, before, after, created_at)`: JSONB on PostgreSQL, JSON on SQLite; written in the same
> transaction as each change; live events are not copied (they stay in `match_events`). Hiding is three
> columns on `tournaments` (`hidden_at`, `hidden_by_id`, `hidden_reason`), not a status: a hidden
> tournament is seen only by its organizer and admins, its scorers lose access, and it sends no notices.
> There is no "archive" state.

---

## 5. Core business logic

### 5.1 Tournament lifecycle
```
draft → registration_open → registration_closed → in_progress → completed → archived
```
- Fixtures can only be generated in `registration_closed` with ≥ `min_teams` approved teams.
- Regenerating fixtures is allowed only while no match has started.
- Tournament becomes `completed` when the final (knockout) or last match (league) is confirmed.

### 5.2 Team registration & approval
- Captain submits team + squad in one form (validated against min/max squad, duplicate names).
- Status flow: `pending → approved | rejected | changes_requested → (edit) → pending`.
- Squad is locked once the tournament is `in_progress` (organizer can override).
- Each status change creates a notification for the captain.

### 5.3 Fixture generation (`services/fixtures.py`)
**Knockout (single elimination)**
1. Bracket size = next power of 2 ≥ N. Byes = size − N.
2. Seed teams (organizer seeds, else random with a stored seed for reproducibility).
3. Standard seeding placement (1 vs 16, 8 vs 9 …) so byes go to top seeds.
4. Create all matches for all rounds up front; link with `next_match_id` + `next_slot`.
5. Bye matches are auto-resolved as `walkover` and winners advanced immediately.

**League (round robin)** — circle method
1. If N is odd add a phantom "BYE".
2. N−1 rounds, N/2 matches per round; rotate all but the first team.
3. Alternate home/away; optional double round robin (`settings.legs = 2`).

**Groups → Knockout**
1. Snake-distribute seeded teams into G groups; round robin per group.
2. Top K per group advance; cross-pairing (A1 vs B2, B1 vs A2).
3. Knockout stage matches are created with empty slots and filled when groups finish.

> **As built.** Format `groups` with `group_count` and `advance_per_group` on the tournament (no separate
> `stages` table: a match's `group_label` is NULL in the knockout, and `home_from`/`away_from` hold slot codes
> like "A1"). Snake draw in registration order or shuffled; byes go to group winners in group order (the
> bracket is drawn before anyone knows which winner is "best"). Same-group teams never meet in the first
> knockout round; with two going through, only in the final. Group results can be corrected until a
> knockout match starts. Code: `services/groups.py`.

**Scheduling helper**: given start date, match duration, daily window and venues, assign `scheduled_at`/`venue` greedily ensuring no team plays twice in overlapping slots. Organizer can drag-reschedule afterwards (fires `time_changed` notifications).

### 5.4 Live scoring (`services/scoring.py` + `sports/*`)

> **As built (Sprint 4).** `services/sports.py` holds one `SportRules` table per sport (football/eFootball,
> esports maps, basketball 1/2/3, generic points, cricket one event per ball: run, wide, no-ball, bye, wicket;
> innings checks are in `services/cricket.py`). `services/scoring.py`
> locks the match row (`SELECT … FOR UPDATE` on PostgreSQL), checks `If-Match` against `matches.version`,
> appends the event (`seq` = last + 1, repeat `client_id` = no-op), recomputes the score from non-voided events
> and bumps `version`. Undo sets `voided_at`. Statuses are `scheduled → live → finished → completed`;
> only `completed` (confirmed by the organizer) feeds the bracket, standings and champion. After commit the
> WebSocket hub sends `changed` on `match:<id>`, `tournament:<id>` and linked `channel:<slug>` topics; clients
> refetch `GET /matches/{id}`. The plan below is the original design.
`SportRules` interface:
```python
class SportRules(Protocol):
    def validate_event(self, match, event) -> None: ...
    def apply_event(self, state: dict, event) -> dict: ...      # returns new score_detail
    def score(self, state) -> tuple[int, int]: ...
    def winner(self, match, state) -> Team | None: ...           # handles ET/penalties/BO-N
    def standings_points(self, result) -> tuple[int, int]: ...   # win=3, draw=1 by default (settings)
```
Request flow for `POST /matches/{id}/events`:
1. Guard: `require_match_scorer`; match status must be `live`.
2. Validate with sport rules; check `If-Match: version`.
3. In one DB transaction: insert event (`seq = match.seq + 1`), update score projection, bump `version`, write audit log.
4. After commit: publish `{type:"event", seq, event, score}` on Redis `match:{id}`.
5. Return new match state.

Ending a match → status `finished`. Organizer (or scorer if `settings.scorer_can_confirm`) **confirms** → `confirmed`, which triggers:
- Winner advanced into `next_match_id` slot (knockout)
- Standings recomputed for the stage/group
- `result_available` notifications to both teams' members and followers
- Publish `tournament:{id}` update (bracket/standings views refresh)

Corrections after confirmation: organizer-only, creates void + new events, re-runs advancement/standings (blocked if the next match already started, unless admin).

### 5.5 Standings & tie-breakers
Points: W=3, D=1, L=0 (configurable). Sort by:
1. Points → 2. Goal/score difference → 3. Scored → 4. Head-to-head points → 5. Fewest red cards (football) → 6. Drawing of lots (organizer sets manually).

Esports: map wins / round difference instead of goals. Cricket: points then **net run rate**.

> **As built (cricket).** League tables sort by points, goal difference, goals scored, name (no head-to-head
> or cards yet). Cricket sorts by points, exact NRR, wins, name: `services/nrr.py` counts overs in balls, a side
> bowled out counts its full quota, no-result matches score `points_draw` and are left out of NRR. Defaults
> are win 2, tie/no result 1, loss 0. A knockout tie is decided by the super-over winner the organizer picks;
> no result is only allowed in leagues; there is no DLS.

Stats (as shown on landing): most wins, best attack, best defence, top scorers (from `goal` events with `player_id`), cards.

### 5.6 Streaming (native, self-hosted) — **implemented**
ArenaHub streams video itself through **MediaMTX** (`media/mediamtx.yml`). See `backend/README.md`.
- **Ingest**: browser studio (WebRTC/WHIP, camera or screen, hot-swap while live), OBS via RTMP, WHIP (OBS 30+) or SRT.
- **Auth**: MediaMTX calls `POST /api/v1/media/auth` for every publish/read; publishing needs the channel's stream key (rotatable).
- **Playback**: WebRTC/WHEP (< 1 s) by default; automatic fallback to HLS (fMP4, hls.js / native Safari, ~3–5 s) on failure or when the stream carries AAC audio.
- **Overlay**: scoreboard (teams, score, clock/period) driven from the studio, drawn on the player.
- **Replays**: per-channel recording toggle → fMP4 segments, listed and played from the watch page (kept 7 days).
- **Status**: live flag, uptime, viewer count and codecs read from the MediaMTX control API.
- **Done**: channels are owned by user accounts (organizer/scorer/admin create; owner or admin manages).
- **Done**: channels can be linked to a fixture (overlay shows its teams and, once confirmed, the official result; fixtures link to their streams); status and overlay changes are pushed over WebSockets; same-origin media URLs (`/media/...`) with an HTTPS dev mode; production nginx + MediaMTX (TLS, TURN) examples in `deploy/`.
- **Done**: scorer events drive the overlay live (score, period, running clock); the organizer can stop a stream (kicks the publisher, blocks re-publishing until resumed), also when confirming a result.
- **Next**: thumbnails.

### 5.7 Notifications
- Created by services on domain events (team status, fixture published, reschedule, result confirmed, scorer assigned, organizer approved).
- Stored in `notifications`; pushed live on `/ws/me` (Redis channel `user:{id}`).
- Bell dropdown with unread count, mark-as-read, filter by type (matches the Signals section).
- Users can "follow" a tournament to receive its result notifications (`follows(user_id, tournament_id)`).

> **As built (follows).** Table `tournament_follows(user_id, tournament_id, created_at)`, keyed by the pair.
> `PUT`/`DELETE /tournaments/{id}/follow` (both safe to repeat; drafts can't be followed),
> `GET /tournaments?following=true`, and `followers` / `following` on every tournament. Followers get
> `fixture_published`, `time_changed`, `match_live` (new), `result_available`, `knockout_draw` (one summary)
> and `champion` (new; also sent to every team's captain). A captain who follows gets one copy of each.
> No email yet. The frontend has a Follow button in the tournament header and a `/following` page
> (status, then the live match, the next match or the champion).

### 5.8 AI helper (stretch) ✅
- Read-only: answers questions using ArenaHub data (rules, tables, results, fixtures) sent along as context; writes recaps, captions and announcement drafts. Setup and design: [`backend/README.md`](../backend/README.md#ai-assistant).
- **Never** gets write tools: the model only receives and returns text. Asked to change a score, it says that the organizer or scorer must do it.
- `POST /ai/chat` (signed in, 10 questions a minute) and `GET /ai/status`. Runs on a local model through Ollama, so there is no API key and no data leaves the server. Off by default.
- Each question stands alone (no conversation memory).

---

## 6. REST API (v1)

Base: `/api/v1`. JSON. Errors: `{ "detail": str, "code": str }`. Pagination: `?page=&size=`.

**Auth**
| Method | Path | Who |
|---|---|---|
| POST | `/auth/register` | public |
| POST | `/auth/login` | public |
| POST | `/auth/refresh` | cookie |
| POST | `/auth/logout` | auth |
| GET | `/me` · PATCH `/me` | auth |
| POST | `/me/organizer-request` | user |

**Admin**
| GET | `/admin/users` · PATCH `/admin/users/{id}` | admin |
|---|---|---|
| GET | `/admin/organizer-requests` · POST `/admin/organizer-requests/{id}/approve\|reject` | admin |
| GET | `/admin/tournaments` · POST `/admin/tournaments/{id}/hide` · `/unhide` (built instead of archive) | admin |
| GET | `/admin/audit-log` · `/tournaments/{id}/audit-log` (its organizer) | admin |

**Tournaments**
| GET | `/tournaments` (filters: sport, status, q) | public |
|---|---|---|
| POST | `/tournaments` | approved organizer |
| GET | `/tournaments/{slug}` | public (if `is_public`) |
| PATCH / DELETE | `/tournaments/{id}` | owner (delete only in draft) |
| POST | `/tournaments/{id}/status` (open/close registration, start, complete) | owner |
| PUT/DELETE | `/tournaments/{id}/follow` (built as PUT, safe to repeat) | auth |

**Teams**
| GET | `/tournaments/{id}/teams` | public (approved only) / owner (all) |
|---|---|---|
| POST | `/tournaments/{id}/teams` (with players[]) | auth → becomes captain |
| GET / PATCH | `/teams/{id}` | captain / owner |
| POST | `/teams/{id}/review` `{decision, note}` | owner |
| POST / PATCH / DELETE | `/teams/{id}/players[/{pid}]` | captain |
| GET | `/me/teams` | auth |

**Fixtures & matches**
| POST | `/tournaments/{id}/fixtures/generate` `{seeding, schedule}` | owner |
|---|---|---|
| POST | `/tournaments/{id}/fixtures/publish` | owner |
| GET | `/tournaments/{id}/matches` · `/bracket` · `/standings` · `/stats` | public |
| GET | `/matches/{id}` (+ events) | public |
| PATCH | `/matches/{id}` (time, venue, stream_url) | owner |
| PUT | `/matches/{id}/scorers` | owner |
| POST | `/matches/{id}/start` · `/pause` · `/end` | scorer |
| POST | `/matches/{id}/events` · DELETE `/matches/{id}/events/{eid}` (void) | scorer |
| POST | `/matches/{id}/confirm` · `/correct` | owner |
| GET | `/me/scoring` (assigned matches) | auth |

**Notifications**
| GET | `/notifications` · POST `/notifications/{id}/read` · POST `/notifications/read-all` | auth |
|---|---|---|

**WebSockets**
| `/ws/matches/{id}` | public | on connect: `{type:"snapshot", match, events, seq}`; then `event`, `status`, `stream` messages |
|---|---|---|
| `/ws/tournaments/{id}` | public | `bracket_updated`, `standings_updated`, `fixture_changed` |
| `/ws/me?token=` | auth | `notification` |

Client rule: if received `seq` ≠ last+1 → refetch `GET /matches/{id}`. Server sends heartbeat every 25 s; client auto-reconnects with backoff.

Types: generate TypeScript types from FastAPI's OpenAPI schema (`openapi-typescript`) into `src/types/api.ts`.

---

## 7. Frontend

### 7.1 Routes
```
/                                   Landing (existing)
/login  /register
/tournaments                        Browse (filters: sport, status)
/t/:slug                            Tournament overview (info, rules, teams)
/t/:slug/fixtures                   Fixtures list by round/date
/t/:slug/bracket                    Bracket view
/t/:slug/standings                  Table + stats
/t/:slug/register                   Team registration (captain)
/matches/:id                        Match page: live scoreboard + stream + timeline (built)
/scorer/matches/:id                 Scorer console (built; the plan below said /dashboard/scoring/:matchId)

/dashboard                          Redirects to role-appropriate home
/following                          Followed tournaments (built; instead of a section on /dashboard/me)
/dashboard/me                       My teams, my matches, followed tournaments
/dashboard/teams/:id                Captain: squad, status, upcoming fixtures
/dashboard/scoring                  Scorer: assigned matches
/dashboard/scoring/:matchId         Scorer console
/dashboard/organizer                Organizer: my tournaments
/dashboard/organizer/new            Create tournament wizard
/dashboard/organizer/:id            Manage: overview | teams | fixtures | matches | scorers | streams | settings
/admin/users, /admin/tournaments, /admin/audit   Admin tabs (built; no organizer requests: admins set roles)
/dashboard/admin                    Admin: users | organizer requests | tournaments | audit log
/notifications
```

### 7.2 Key screens
| Screen | Notes |
|---|---|
| Create tournament wizard | 4 steps: basics → format & rules → registration limits → review. Format-specific settings (best_of, legs, groups count, advance K). |
| Team review queue | Table of pending teams, squad drawer, approve/reject/request-changes with note. |
| Fixture generator | Preview generated fixtures/bracket before publishing; reseed / regenerate; scheduling form. |
| Scorer console | Large tap targets (mobile-first, used on touchline), sport-specific buttons (Goal/Card for football, Map result for esports, Innings update for cricket), undo last event, match clock, connection indicator, offline queue with retry. |
| Match page | Scoreboard (animated digits like `LiveMatch.tsx`), event timeline, stream embed, viewer count (WS connections). |
| Bracket | Reuse SVG layout logic from `Bracket.tsx`, generalised to any round count & byes. |
| Standings | Reuse table/animation from `Standings.tsx`, fed by API. |
| Notifications | Bell with unread badge; list grouped by type (from `Signals.tsx`). |

### 7.3 Frontend infrastructure
- `lib/api.ts`: fetch wrapper with JWT attach, 401 → refresh → retry once.
- `lib/ws.ts`: reconnecting WebSocket with seq-gap detection; `useMatchLive(id)` hook writes into TanStack Query cache.
- `AuthProvider` + `<RequireRole>` route guard (UX only; backend is the real guard).
- Shared UI kit in `components/ui` matching landing style (2px borders, Archivo display font, primary accent).
- Accessibility: keyboard navigation, aria-live region for score changes, reduced-motion support.

---

## 8. Non-functional requirements

| Concern | Target / approach |
|---|---|
| Latency | Score event → viewer screen < 1 s (p95) |
| Concurrency | ≥ 1,000 concurrent viewers per match on a single small VM (Redis fan-out allows horizontal scale) |
| Security | Argon2 hashing, JWT short-lived, refresh rotation, CORS allow-list, rate limit auth & all writes (bigger budget for live scoring), security headers + CSP, 1 MB body cap, input validation via Pydantic, SQL via ORM only, stream keys checked by the media auth hook and rotatable, MediaMTX control API bound to localhost |
| Integrity | Append-only events, audit log, optimistic locking, organizer confirmation of results |
| Privacy | Student IDs visible only to organizer/admin; public pages show names only |
| Reliability | Scorer console queues events offline and replays in order |
| Observability | Structured JSON logs, request IDs, `/health` and `/ready` endpoints |

---

## 9. Testing strategy

| Level | Tool | Focus |
|---|---|---|
| Unit (backend) | pytest | fixture generators (N = 2…33, byes, odd teams), standings & tie-breakers, sport rules, permission guards |
| Property tests | hypothesis | round robin: every pair meets exactly once per leg; no team twice per round |
| API integration | pytest + httpx + test Postgres | each endpoint × each role (403 matrix) |
| Realtime | pytest async WS client | event published → received by subscribers; seq ordering |
| Unit (frontend) | Vitest + Testing Library | forms, bracket rendering, ws hook |
| E2E | Playwright | Case-study flow: create tournament → register 4 teams → approve → generate → score → confirm → standings updated |
| Load (once) | Locust / k6 | 1,000 WS viewers on one match |

Coverage goal: ≥ 80 % on `services/` and `sports/`.

---

## 10. DevOps

- **Local**: `docker compose up` (postgres, redis, api with reload); `pnpm dev` for web. Seed script creates demo org, users for each role, and the "Campus Cup" tournament from the landing page.
- **Config**: `.env` (never committed) + `.env.example` committed.
- **CI (GitHub Actions)**: on PR → ruff + mypy + pytest (with Postgres/Redis services); pnpm typecheck + vitest + build; Playwright on main.
  *Implemented:* `.github/workflows/ci.yml` runs pytest on PostgreSQL 17 + migration check, typecheck + build, and the Playwright e2e suite on every push and PR.
- **Deploy** (simple, free/cheap tier): frontend → Vercel/Netlify; API → Render/Railway/Fly.io; managed Postgres + Redis (e.g. Neon + Upstash). WebSocket-capable host required for the API.
- **Migrations**: Alembic, run on deploy.
- **Branching**: `main` protected; feature branches; PR review by one teammate; conventional commits.

---

## 11. Delivery plan (12 weeks)

Each sprint = 2 weeks, ends with a demo.

### Sprint 1 (Weeks 1–2) — Foundations
- [x] React Router with lazy pages; landing kept at `/`
- [x] `backend/` scaffold: FastAPI, config, SQLAlchemy, Alembic (no Docker Compose: SQLite by default, PostgreSQL supported)
- [x] Models: users, refresh_tokens, tournaments, teams, players (no organizations: not needed so far)
- [x] Auth: register/login/refresh/logout/me, password reset, bcrypt, JWT; role guards; login rate limits
- [x] Frontend: API client, AuthProvider, login/register pages, app shell & nav
- [x] CI pipeline (GitHub Actions), `backend/.env.example`, demo seed
**Demo**: sign up, log in, see role-specific empty dashboard.

### Sprint 2 (Weeks 3–4) — Tournaments & Teams
- [x] Admin assigns roles (organizer, scorer, …) on the Users page (instead of a request form)
- [x] Tournament CRUD + lifecycle transitions; create-tournament form
- [x] Public browse & tournament overview pages
- [x] Team registration with squad; reusable teams, player invitations; captain and player pages
- [x] Team review queue (approve/reject/request changes)
- [x] Notifications table + REST list (pushed live since the polish pass)
**Demo**: Workflow steps 1–3 end to end.

### Sprint 3 (Weeks 5–6) — Fixtures, Bracket, Standings
- [x] `matches` model; knockout (with byes) and league (single/double round robin) generators + tests. Groups + knockout added in Sprint 5
- [x] Kick-off times with time zones, venue, reschedule UI, publish fixtures
- [x] Fixture list, bracket view, standings view
- [x] Standings service + tie-breakers
- [x] Scorer assignment UI
**Demo**: generate & publish fixtures for 8 teams (knockout) and 6 teams (league).

### Sprint 4 (Weeks 7–8) — Live scoring & realtime
- [x] `match_events`, sport rules (football, esports, basketball, generic points), scoring service, optimistic locking (`version` + `If-Match`), idempotent events (`client_id`)
- [x] WebSocket topics `match:<id>` and `tournament:<id>` on the shared `/api/v1/ws` hub (in-process; Redis only for several API servers)
- [x] Scorer console (mobile-first, `/scorer/matches/:id`), undo/void, offline queue
- [x] Match page with live scoreboard + stream + timeline (`/matches/:id`)
- [x] Finish → organizer confirms → bracket advance → standings recompute → notify; optional stop of the linked streams
- [x] Tournament stats: top scorers, cards
**Demo**: two phones — scorer pushes a goal, viewer sees it in < 1 s; bracket advances (e2e test "sprint demo"; measured ~400 ms locally).

### Sprint 5 (Weeks 9–10) — Streaming, notifications, cricket, admin
- [x] Native streaming: MediaMTX ingest (browser WHIP, OBS RTMP/WHIP/SRT), WebRTC + HLS player, scoreboard overlay, replays (done early)
- [x] Link channels to matches (overlay shows the fixture and its official result, and the live score from scorer events)
- [x] Live notifications and bell over one WebSocket (`/api/v1/ws`, topic `user:<id>`)
- [x] Follow tournaments: Follow button, `/following` page; followers hear fixtures, live matches, results, the knockout draw and the champion
- [x] Cricket: overs per innings, scorecard results, NRR standings, and (beyond the plan) live ball-by-ball scoring with the overlay
- [x] Admin console: users and roles
- [x] Tournament moderation (hide / unhide with a reason) and the audit log (admin page; History for organizers)
- [x] Result correction flow
**Demo**: full Case Study scenario with live stream.

### Sprint 6 (Weeks 11–12) — Hardening & release
- [x] Permission matrix tests: every endpoint × 11 kinds of caller, refused calls change nothing, hidden and draft tournaments answer like missing ones (fixed: they used to answer 403, revealing they exist)
- [x] Case-study browser test: one knockout run entirely in the app (organizer, four captains, a scorer's phone, a visitor watching, a follower) from the first click to the champion
- [x] Load test (`loadtest/live_match.py`): 200 viewers on one live match see each goal in 0.4 s (p50), 0.6 s (p95); fixed two deadlocks it found (database session clean-up and responses waiting for worker threads)
- [x] Security pass: write limits per user / live scoring / visitor (429 + Retry-After), 1 MB body cap, security headers on the API and a CSP for the web app (nginx example), production settings check (https origins, no `*`, real secret)
- [x] Accessibility pass, mobile QA (`e2e/a11y.spec.ts`): an axe-core WCAG 2.1 AA scan of 29 pages for every role, on desktop and a 390 px phone, with no sideways scrolling allowed, plus a keyboard-only run (skip link, sign in, the menu, approving a team, the scorer's Start match). Fixed 144 low-contrast texts (a darker orange for text on light backgrounds), 56 controls whose spoken name didn't match the visible text, tables that scrolled without keyboard access, and four phone layouts that were wider than the screen (the score entry form, the home page title and table, the admin users table)
- [x] Deployment kit (`deploy/README.md`): Docker Compose with PostgreSQL, the API, MediaMTX and Caddy (automatic HTTPS, same headers and CSP as the nginx example); the API migrates on start; `python -m app.make_admin` for the first admin; `deploy/smoke_test.py` checks a running site from outside, including an RTMP stream played back as HLS; CI builds the whole stack and runs it on every push
- [x] Demo setup without a server (`docs/DEMO.md`): `pnpm demo` runs everything on a laptop for phones on its Wi-Fi (the built app, http for everyone and https for phone cameras, a QR code), and `pnpm demo:check` proves that phones can browse, score, broadcast and watch. The team has no server or domain, so the final demo runs from a laptop. The deployment kit is ready for when one is available
- [x] Docs: README, API overview (`docs/api/README.md`) with the exported OpenAPI (`docs/api/openapi.json`, kept current by a test), user guide per role (`docs/USER_GUIDE.md`), outline of the final report and presentation with a demo script (`docs/REPORT_OUTLINE.md`), `CHANGELOG.md`; version 1.0.0
- [x] Stretch: AI helper (§5.8): read-only Q&A, recaps and announcement drafts on a local model (Ollama), off by default
**Demo**: final presentation on production URL.

### Milestones
| M | Week | Exit criteria |
|---|---|---|
| M1 | 2 | Auth + roles working, CI green |
| M2 | 4 | Tournament + team approval flow complete |
| M3 | 6 | Fixtures/bracket/standings from real data |
| M4 | 8 | Realtime live scoring working |
| M5 | 10 | Feature complete (MVP) |
| M6 | 12 | Deployed, tested, documented (tested and documented ✅; runs from a laptop for the demo, ready for a server) |

---

## 12. Suggested team split (4–5 members)

| Member | Ownership |
|---|---|
| A — Backend lead | Auth, permissions, tournaments/teams API, DB & migrations |
| B — Backend / algorithms | Fixture generation, scheduling, standings, sport rules |
| C — Realtime | Redis, WebSockets, scoring service, notifications |
| D — Frontend lead | Router, API/WS clients, organizer & admin dashboards |
| E — Frontend / QA | Public pages, match page, scorer console, E2E tests, deployment |

Everyone: write tests for their own code, review one PR per day.

---

## 13. Risks & mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Realtime complexity (reconnects, ordering) | Viewers see wrong score | `seq` + snapshot-on-connect + refetch on gap; DB is source of truth |
| Fixture edge cases (odd N, byes) | Broken brackets | Property-based tests for N = 2…64 |
| Cricket scoring scope creep | Delays MVP | Simplified innings model only; ball-by-ball is stretch |
| Two scorers on one match | Conflicting scores | Optimistic locking (`version`), event log, organizer confirmation |
| WebRTC blocked by NAT/firewall, or server bandwidth limits | No / choppy video | Automatic HLS fallback, TURN server, recommend 2.5 Mbps 720p; put HLS behind a CDN if audiences grow |
| Free-tier hosts sleeping / no WS | Demo fails | Test WS on chosen host in Sprint 1; keep a local Docker demo fallback |
| Team availability during exams | Missed sprint | Clear ownership, small PRs, MVP prioritised over stretch |

---

## 14. Definition of Done (per feature)
1. Backend endpoint + permission guard + Pydantic schemas
2. Unit/integration tests pass in CI
3. Frontend screen wired to API, loading/error/empty states
4. Works on mobile width (≥ 360 px) and keyboard-accessible
5. Audit log / notifications emitted where relevant
6. Reviewed and merged to `main`; demoable on staging

---

## 15. Next steps (after 1.0.0)
1. Rehearse the laptop demo ([`DEMO.md`](DEMO.md): `pnpm demo --reset`, then `pnpm demo:check`), and write the final report from [`REPORT_OUTLINE.md`](REPORT_OUTLINE.md).
2. If a server and domain become available: deploy with [`deploy/README.md`](../deploy/README.md).
3. AI helper: tested with the real model on the demo laptop. To show it in the demo, switch it on ([`backend/README.md`](../backend/README.md#ai-assistant)) and rehearse the questions.
