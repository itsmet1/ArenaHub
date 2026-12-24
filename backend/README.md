# ArenaHub backend

FastAPI app for the whole platform: accounts and roles, tournaments, team registration and review,
fixtures (knockout brackets, round-robin leagues, and groups followed by a knockout), results, standings, notifications (and following tournaments), and live video
streaming. All endpoints are under **`/api/v1`**. Design diagrams (ER, use cases, state machines) are in
[`docs/DESIGN.md`](../docs/DESIGN.md).

Three processes run in development:

| Process | Port(s) | What it does |
|---|---|---|
| **Vite** (frontend) | 3000 (`pnpm dev:https`: 3443) | React app; proxies `/api` → 8000 and `/media/{webrtc,hls,playback}` → MediaMTX |
| **FastAPI** (this folder) | 8000 | Tournaments, teams, fixtures, results, users, notifications; streaming channels and the media server's auth hook |
| **MediaMTX** (`media/`) | 1935 RTMP · 8890 SRT · 8889 WebRTC · 8888 HLS · 9996 replays · 9997 control API (localhost) | Receives, records and serves the video |

```
 OBS ──RTMP/SRT/WHIP──┐                              ┌──WebRTC (WHEP, <1 s)──► viewer
                      ├──► MediaMTX ──(record fMP4)──┤
 Browser ──WHIP───────┘        │                     └──HLS (~3-5 s)─────────► viewer
                               │ every publish/read
                               ▼
                   FastAPI POST /api/v1/media/auth  (checks the stream key)
```

## 1. Run the API

Needs **Python 3.10+** (3.13 tested). On macOS: `brew install python@3.13`.

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Create the database — pick ONE:
.venv/bin/python -m app.seed                          # demo data (DESTRUCTIVE: wipes ArenaHub tables, rebuilds via migrations)
.venv/bin/python -m alembic -c alembic.ini upgrade head   # empty schema, keeps nothing to wipe

.venv/bin/uvicorn app.main:app --reload --port 8000     # or: pnpm dev:api from the repo root
```

On Windows use `.venv\Scripts\python` instead of `.venv/bin/python`.

The API refuses to start unless the database is at the latest migration. If it says
**"Database Alembic revision mismatch"**, run one of the two commands above (see *Database migrations*).

Docs: http://localhost:8000/docs (the same reference is saved in [`docs/api/openapi.json`](../docs/api/openapi.json), with an
overview in [`docs/api/README.md`](../docs/api/README.md); refresh it with `.venv/bin/python -m app.export_openapi`) ·
Tests: `.venv/bin/python -m pytest -q`

### Demo accounts (after `app.seed`; password `arena123` for all)

| Role | Email |
|---|---|
| Admin | admin@arenahub.dev (Admin → Users, Tournaments (moderation), Audit log) |
| Organizer | organizer@arenahub.dev |
| Scorer | scorer@arenahub.dev |
| Viewer | viewer@arenahub.dev (follows Campus Cup and Freshers Futsal, with some of their news in the bell) |
| Team Captain | cs@arenahub.dev (also mech, eee, civil, arts, business, law, medicine, nova, hexa, rift) |

**More accounts for trying features by hand** (fresh captains without teams, players to invite, a second
organizer/scorer/admin, viewers): `.venv/bin/python -m app.demo_users`. It never deletes anything, skips
accounts that already exist, and can be run on a database you're using. Same password; the list is in
`app/demo_users.py`.

Seed tournaments: **Campus Cup** (football league with results), **Inter-Dept Cup** (knockout, quarter-finals
part played), **Valorant Campus Open** (esports, registration open, teams awaiting approval), **Winter T20**
(cricket league, 20 overs, two matchdays played with one washed out, so the net run rate table has data),
**Freshers Futsal** (groups + knockout: 8 teams in 2 groups, two of three matchdays played, semi-finals waiting
as "Group A winner v Group B runner-up"), and **Win A Phone Cup** (a spam tournament an admin has hidden: only the
organizer and admins see it).

Follows: the viewer follows Campus Cup and Freshers Futsal; Demo Captain follows Freshers Futsal. The audit log
starts with a few entries (tournaments created, a team approved, a reschedule, a corrected result, the hide).

### Roles

Each user has one role. Sign-up offers **Viewer**, **Player** or **Team Captain**; an admin hands out Organizer and
Scorer on the Users page. Viewers who accept a team invitation become Players. Every check runs on the server (`app/security.py`, `app/routers/`).

| Action | Admin | Organizer | Captain | Scorer | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| View tournaments, fixtures, bracket, table | ✓ | ✓ | ✓ | ✓ | ✓ |
| Create a tournament | ✓ | ✓ | | | |
| Open/close registration, review teams, generate fixtures, assign scorers | ✓ | own | | | |
| Register a team + squad; edit it while pending | ✓ | | own | | |
| Enter or correct a result | ✓ | own | | assigned only | |
| Change roles, disable accounts | ✓ | | | | |

SQLite (`backend/arenahub.db`) is used by default. Point at PostgreSQL with
`ARENAHUB_DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/arenahub`
(install dependencies with `pip install -r requirements.txt`). Copy `backend/.env.example` to
`backend/.env` and replace `YOUR_PASSWORD` locally. Never commit a real password.

## 2. Run the media server

```bash
pnpm dev:media        # = cd media && ./mediamtx mediamtx.yml
```

**Shortcut:** run `pnpm dev`, `pnpm dev:api` and `pnpm dev:media`, each in its own terminal tab.

The binary is git-ignored, so each teammate needs it once. Download the archive for your OS from
https://github.com/bluenviron/mediamtx/releases (v1.22.1 is tested), check it against the release's
`checksums.sha256`, and extract `mediamtx` (`mediamtx.exe` on Windows) into `media/`.
On macOS, if Gatekeeper blocks it: `xattr -d com.apple.quarantine media/mediamtx`.

Run it from `media/` so recordings land in `media/recordings/` (git-ignored).
Every publish is authorised by the API, so keep the API running. If MediaMTX restarts, the API
pushes the per-channel recording settings back within ~10 s.

## 3. Go live

1. Sign in as an organizer or scorer (after seeding: `organizer@arenahub.dev` / `arena123`), open
   http://localhost:3000/live → **Go live** → create a channel. You land in the **Studio**. The seed data
   already has one: http://localhost:3000/studio/campus-cup-live
2. Choose one:
   - **This browser**: pick Camera or Screen → **Go live**. You can switch camera ↔ screen while live without dropping viewers.
   - **OBS (RTMP)**: Settings → Stream → Service *Custom*; paste *Server* and *Stream key* from the studio.
   - **OBS 30+ (WHIP)**: Service *WHIP*; paste *Server* and *Bearer token*. This gives sub-second latency **with** audio.
3. Open the viewer page (`/live/<slug>`) on another device. Use the studio's scoreboard panel to update the overlay.

### Latency & audio
| Ingest | Audio codec | Viewer gets |
|---|---|---|
| Browser (WHIP) | Opus | WebRTC, < 1 s |
| OBS WHIP | Opus | WebRTC, < 1 s |
| OBS / phone RTMP | AAC | HLS ~3–5 s (the player switches automatically, because browsers can't play AAC over WebRTC) |

HLS uses standard fMP4 segments rather than Low-Latency HLS: LL-HLS needs TLS on iPhones and breaks there when a
phone or browser encoder's frame timing varies. WebRTC is the low-latency path; HLS is the one that plays everywhere.

Viewers can toggle **Low latency / Stable** in the player at any time.

## API: live scoring

| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/matches/{id}` | public (draft tournaments: organizer/admin): score, clock, period, sport rules, timeline, `can_score`, `can_confirm`; rosters for scorers. Sends an `ETag` with the match `version` |
| POST | `/api/v1/matches/{id}/start` | assigned scorer, tournament organizer or admin: `scheduled` → `live` (also reopens a `finished` match) |
| POST | `/api/v1/matches/{id}/events` | same: `{kind, team_id, player_id?, player_name?, value?, client_id}`. `If-Match: <version>` (409 if stale); a repeated `client_id` returns the existing event (200, else 201) |
| POST | `/api/v1/matches/{id}/events/{event_id}/undo` | same: voids the event, the score is recomputed |
| POST | `/api/v1/matches/{id}/clock` | same: `{action: start|stop|set, seconds?}` (periods are `period` events) |
| POST | `/api/v1/matches/{id}/finish` | same: `live` → `finished`; notifies the captains and the organizer |
| POST | `/api/v1/matches/{id}/confirm` | tournament organizer or admin: `finished` → `completed` (bracket, standings, champion, notifications). Optional `{winner_team_id}` for a knockout draw (cricket: the super-over winner), `{no_result: true}` for an abandoned cricket league match. The confirm form then stops the chosen streams with `POST /channels/{slug}/stop` |
| GET | `/api/v1/tournaments/{id}/stats` | public (drafts private): top scorers and cards from match events |

Events allowed per sport come from `app/services/sports.py`. `POST /matches/{id}/result` (the form for a
result entered afterwards) is refused while a match is live or awaiting confirmation.

### Cricket

Limited overs, one innings per side; `tournaments.overs_per_innings` (1–50, default 20) is set when the
tournament is created and can only change before any match starts. Points default to win 2, tie or no
result 1, loss 0. There is no DLS.

- **Live, one event per ball.** The `team_id` of an event is the batting side. Kinds: `run` (`value` 0–6,
  legal ball), `wide` (1–5 runs, not legal), `no_ball` (1–7, not legal), `bye` (1–4, legal), `wicket` (legal).
  Periods: `1st innings`, `Innings break`, `2nd innings`. The server refuses a ball for the wrong side, after
  10 wickets, after the overs run out or once the target is passed. An event's `minute` holds the innings'
  legal balls after it (18.3 overs = 111 balls).
- **Scorecard afterwards.** `POST /matches/{id}/result` takes `home_score`/`away_score` (runs),
  `home_wickets`/`away_wickets`, `home_overs`/`away_overs` (e.g. `"18.3"`), `batted_first_team_id`, and in a
  knockout tie `winner_team_id` (super over). League only: `{no_result: true}` with no figures.
- **Match responses** add `home_wickets`, `away_wickets`, `home_balls`, `away_balls`, `batted_first_team_id`,
  `no_result`, `overs_per_innings`, `result_text` ("Arts XI won by 6 wickets (15 balls left)") and, while
  live, `live_text` ("Mech XI need 41 from 30 balls").
- **Standings** are ordered by points, then net run rate, wins and name, and add `no_result`, `balls_faced`,
  `balls_bowled` and `nrr` per row (`cricket: true` on the response). A side bowled out counts its full
  quota of overs; no-result matches are left out of NRR.
- **Stream overlay:** a linked channel's scoreboard adds `home_wickets`, `away_wickets` and `note` (the live
  or result line); `clock` shows the overs.

### Groups + knockout

Format `groups`: `group_count` (2–8, default 2) and `advance_per_group` (1–4, default 2) are set when the
tournament is created; the team limit must hold at least `group_count × (advance_per_group + 1)` teams. Both
can change until the fixtures are generated (reset them to redraw).

- **Draw** (`POST /tournaments/{id}/fixtures`, `shuffle` and `double_round_robin` as for leagues): teams are
  dealt into groups in a snake (A B, then B A) and each group plays a round robin; matchday N holds every
  group's Nth round. The knockout bracket is created at the same time, with empty slots labelled by where
  they are filled from (`home_from` / `away_from`: `A1` = Group A winner, `B2` = Group B runner-up).
  Winners take the top seeds and any byes; teams from one group never meet in the first knockout round, and
  with two going through only in the final (A1 v B2, B1 v A2).
- **Responses:** teams carry `group_label`; matches carry `group_label` (null for knockout matches),
  `home_from`, `away_from` and `knockout` (true when the match needs a winner).
- **Standings** return `groups: [{label, table, advance, complete}]` (and an empty `table`), ranked as a
  league (cricket: net run rate). Played/total counts group matches only.
- **Into the knockout:** when the last group match is completed, the qualifiers fill their slots and the
  captains get a `knockout_draw` notification (through, and who they play, or out). A corrected group result
  redraws the knockout until a knockout match starts; after that group results are refused (409).
  Group matches may be drawn (cricket: no result); knockout matches need a winner.

### Following tournaments

Any signed-in user (any role) can follow a tournament that isn't a draft.

| Method | Path | Notes |
|---|---|---|
| PUT | `/api/v1/tournaments/{id}/follow` | follow; following again changes nothing. Drafts: 404 (400 for their organizer) |
| DELETE | `/api/v1/tournaments/{id}/follow` | unfollow; fine when not following |
| GET | `/api/v1/tournaments?following=true` | the tournaments you follow (401 signed out) |

Every tournament response carries `followers` (a count, never who) and `following` (for the signed-in user).

Followers get these notifications, as the teams' captains do. Someone who is both gets one copy:

| Type | When |
|---|---|
| `fixture_published` | fixtures are generated |
| `time_changed` | a match's kick-off moves |
| `match_live` | a match kicks off (not when a finished match is reopened); links to `/matches/{id}` |
| `result_available` | a result is entered, confirmed or corrected |
| `knockout_draw` | groups format: the group stage fills the knockout. Captains hear about their own team; other followers get the first round in one notice |
| `champion` | a final or the last league match crowns a champion, or a correction changes who. Also sent to every approved team's captain |

Registrations, approvals, scorer assignments and "full time" notices stay with the organizer and captains.

### Moderation and the audit log

Admins can **hide** a tournament (with a reason of 5–300 characters the organizer is shown). While hidden it
behaves like a draft: only its organizer and admins see it; everyone else, including its captains, players,
assigned scorers and followers, gets 404, and it sends nobody its news. A linked stream keeps playing without
the fixture. The organizer can keep editing it; only an admin can unhide it.

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/v1/admin/tournaments?q=&hidden=` | admin | every tournament, drafts and hidden ones included |
| POST | `/api/v1/admin/tournaments/{id}/hide` | admin | `{reason}`; 409 if already hidden; tells the organizer (`tournament_hidden`) |
| POST | `/api/v1/admin/tournaments/{id}/unhide` | admin | 409 if not hidden; tells the organizer (`tournament_unhidden`) |
| GET | `/api/v1/admin/audit-log?tournament_id=&actor_id=&action=&before_id=&limit=` | admin | newest first; `action=match` matches every `match.*`; page with `before_id` = the last id; `limit` ≤ 100 |
| GET | `/api/v1/tournaments/{id}/audit-log?before_id=&limit=` | organizer, admin | that tournament's history |

Tournaments carry `hidden_at`, `hidden_reason` and `hidden_by`. The **audit log** is append-only (nothing
edits or deletes entries). Each entry has `actor`, `action`, `entity` / `entity_id`, `tournament`, a
one-line `summary`, and `before` / `after` (only the fields that changed). Recorded actions:
`tournament.created`, `.updated`, `.status_changed`, `.deleted`, `.hidden`, `.unhidden`; `fixtures.generated`,
`.reset`; `team.reviewed`; `match.updated` (time, venue, scorer), `.result_entered`, `.result_corrected`,
`.result_confirmed`; `user.role_changed`, `.disabled`, `.enabled`; `channel.stopped`, `.resumed`. Live events
aren't copied (`match_events` keeps them, with who recorded or undid each). An entry is written in the same
transaction as its change, so a refused or failed change leaves none.

### AI assistant
A read-only assistant at `/assistant`. It's off by default, and the menu link only shows when it's on.

1. Install [Ollama](https://ollama.com) and download the model (about 5 GB): `ollama pull qwen3:8b`.
2. Set `ARENAHUB_AI_ENABLED=true` in `backend/.env` and restart the API.

- `POST /ai/chat` takes `{"message", "context": {"tournament_id", "categories"}}`. `GET /ai/status` says
  whether it's on. Both need a signed-in user; 10 questions a minute each, 4 answers at once.
- `services/ai/context.py` collects the data: only what the user may see (`services/moderation.py`), with
  tables from `services/standings.py`, and no emails, player names or ids. Long lists are shortened to fit
  the model, and say how many records there really are.
- What the model gets wrong is worked out in code: the next match, overdue matches, the winner with the
  score, teams waiting for approval, and who is through or out in a bracket. Missing facts are sent as
  "not set", so it doesn't fill them in from another tournament.
- The model has no tools: text in, text out. Its answers can be wrong, so the page says to check them.
- The normal tests use a stand-in. To test the real model:
  `ARENAHUB_RUN_REAL_OLLAMA_TESTS=1 .venv/bin/python -m pytest real_model_tests -q`.

## API: streaming

Every endpoint, with who may call it, is listed in [`docs/api/README.md`](../docs/api/README.md), and in full
at http://localhost:8000/docs.


| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/channels` | public: live first, with viewer counts. `?mine=true`: your channels (signed in). `?tournament_id=`: streams of that tournament's fixtures |
| GET | `/api/v1/channels/linkable-matches` | Organizer, Scorer or Admin: unplayed fixtures you may put on a stream |
| POST | `/api/v1/channels` | Organizer, Scorer or Admin: you become the owner; returns ingest details |
| GET | `/api/v1/channels/{slug}` | public: scoreboard, playback URLs, live status, owner, `can_manage` |
| PATCH | `/api/v1/channels/{slug}` | owner or admin: title, scoreboard, record flag. `match_id` links a fixture (its organizer, assigned scorer or an admin; `null` unlinks): the overlay then shows its teams and, once confirmed, the official result |
| DELETE | `/api/v1/channels/{slug}` | owner or admin |
| GET | `/api/v1/channels/{slug}/ingest` | owner or admin: RTMP/SRT/WHIP URLs + stream key |
| POST | `/api/v1/channels/{slug}/rotate-key` | owner or admin |
| POST | `/api/v1/channels/{slug}/stop` | owner, admin, or the linked match's organizer: kicks the publisher from MediaMTX and refuses new publishes. Returns `kicked`: true / false (nobody was publishing) / null (MediaMTX unreachable) |
| POST | `/api/v1/channels/{slug}/resume` | owner or admin: allows publishing again |
| GET | `/api/v1/channels/{slug}/recordings` | public: replay segments with MP4 URLs |
| POST | `/api/v1/media/auth` | called by MediaMTX only (checks the stream key) |

Signed-in requests send `Authorization: Bearer <token>` from `/api/v1/auth/login`. The stream key is a
separate secret for encoders (OBS / the browser studio) and never appears in public responses.

## Configuration (`ARENAHUB_*` env vars or `backend/.env`)

| Variable | Default | Notes |
|---|---|---|
| `ARENAHUB_ENV` | `development` | `production` refuses to start without a real `ARENAHUB_SECRET_KEY`, or with non-https CORS origins or app URL; it also turns on HSTS |
| `ARENAHUB_DATABASE_URL` | `sqlite:///./arenahub.db` | PostgreSQL: `postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/arenahub` |
| `ARENAHUB_SECRET_KEY` | dev value | JWT signing key: a random string of 32+ chars in production |
| `ARENAHUB_ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime; the browser renews it silently |
| `ARENAHUB_REFRESH_TOKEN_DAYS` | `14` | How long a sign-in lasts without activity (httpOnly cookie, rotates on use) |
| `ARENAHUB_APP_BASE_URL` | `http://localhost:3000` | Used to build password-reset links |
| `ARENAHUB_PASSWORD_RESET_MINUTES` | `30` | Reset-link lifetime (single use) |
| `ARENAHUB_SMTP_HOST` / `_PORT` / `_USERNAME` / `_PASSWORD` / `_FROM` / `_STARTTLS` | unset | Email delivery. Unset: emails are written to the API log instead |
| `ARENAHUB_MAIL_OUTBOX` | unset | Development: also append unsent emails to this file |
| `ARENAHUB_CORS_ORIGINS` | `["http://localhost:3000"]` | JSON list of exact origins (`*` is refused: the sign-in cookie needs named origins) |
| `ARENAHUB_WRITE_LIMIT_PER_MINUTE` | `120` | Writes per signed-in user per minute (see [Security](#security)) |
| `ARENAHUB_LIVE_WRITE_LIMIT_PER_MINUTE` | `600` | Live-scoring writes (events, undo, clock) per user per minute |
| `ARENAHUB_GUEST_WRITE_LIMIT_PER_MINUTE` | `30` | Writes per minute from one address without a valid sign-in |
| `ARENAHUB_MAX_BODY_BYTES` | `1000000` | Larger request bodies get 413 |
| `ARENAHUB_AI_ENABLED` | `false` | The [AI assistant](#ai-assistant) |
| `ARENAHUB_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Where Ollama listens |
| `ARENAHUB_OLLAMA_MODEL` | `qwen3:8b` | The model (download it with `ollama pull`) |
| `ARENAHUB_OLLAMA_CONTEXT_TOKENS` / `ARENAHUB_AI_MAX_ANSWER_TOKENS` | `8192` / `700` | Longest prompt plus answer / longest answer |
| `ARENAHUB_AI_TIMEOUT_SECONDS` | `120` | How long to wait for an answer |
| `ARENAHUB_MAX_CONCURRENT_REQUESTS` | `32` | Requests handled at once; the rest queue. Keep it below 40 (worker threads and database connections) |
| `ARENAHUB_MEDIAMTX_API_URL` | `http://127.0.0.1:9997` | internal only |
| `ARENAHUB_MEDIAMTX_PLAYBACK_URL` | `http://127.0.0.1:9996` | internal only |
| `ARENAHUB_PUBLIC_RTMP_URL` | `rtmp://localhost:1935/live` | what broadcasters see |
| `ARENAHUB_PUBLIC_SRT_HOST` | `srt://localhost:8890` | |
| `ARENAHUB_PUBLIC_WEBRTC_URL` | `/media/webrtc` | WHIP/WHEP base. Relative = served by the web app's origin (Vite proxy in dev, reverse proxy in production) |
| `ARENAHUB_PUBLIC_HLS_URL` | `/media/hls` | |
| `ARENAHUB_PUBLIC_PLAYBACK_URL` | `/media/playback` | replay downloads |

## Security

Every check runs on the server; the UI hiding a button is never the only protection.

- **Roles and visibility**: `app/security.py` (sign-in, role guards) and `app/services/moderation.py`
  (drafts and hidden tournaments are visible only to the organizer and admins). To everyone else such a
  tournament, its matches and its audit log answer exactly like a made-up id (usually `404`), for reads
  and writes alike, so probing ids can't reveal that one exists. Being allowed to see a tournament but
  not to manage it gives `403`.
- **Permission tests**: `tests/test_permissions.py` lists every endpoint with who may call it, then
  calls each one as a visitor, a disabled account, a viewer, a player, two captains, two scorers, two
  organizers and an admin. Refused calls must give the right status and leave every database row
  untouched; allowed ones must succeed. It also checks hidden and draft tournaments look missing, and
  fails if an endpoint is added without a row in its table.
- **Sign-in limits** (`app/services/rate_limit.py`): 5 wrong passwords per account and 50 per address in 15
  minutes, 20 sign-ups per address an hour, 3 reset emails per address an hour.
- **Write limits** (`app/middleware.py`): every POST/PUT/PATCH/DELETE under `/api/v1` counts towards a
  per-minute budget: per signed-in user (120), a separate, bigger one for live scoring (600), and per
  address for visitors and invalid tokens (30). Reads, WebSockets, `/auth/*` (limited above) and the media
  server's `/media/auth` hook are not counted. Over the limit: `429` with `Retry-After` and a message the
  app shows as it is. The counters live in the API process; with several API servers, move them to Redis.
- **Body size**: bodies over 1 MB get `413`, with or without a `Content-Length`.
- **Headers on every API response**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store`,
  a `Content-Security-Policy` that allows nothing (JSON only; `/docs` and `/redoc` are left without it so
  their scripts load), and in production `Strict-Transport-Security`. The web app's own headers, including
  its CSP, are set by the reverse proxy: see `deploy/nginx.conf.example`.
- **Production settings check**: the API refuses to start with the development secret key, a `*` CORS
  origin, or http origins or app URL.

## Database migrations

The schema is defined only by the Alembic migrations in `backend/alembic/versions/`; nothing in the app
creates tables directly (`app.seed` rebuilds the schema by running the migrations too). On startup the
API checks the database is at the latest migration ("head") and refuses to run otherwise. It never
migrates automatically.

Run from `backend/` (Windows: `.venv\Scripts\python`):

| Situation | Command |
|---|---|
| New, empty database | `.venv/bin/python -m alembic -c alembic.ini upgrade head` |
| Pulled code with new migrations (e.g. `0010_follows`, `0011_moderation`; the API refuses to start until you do) | `.venv/bin/python -m alembic -c alembic.ini upgrade head` |
| Want demo data (wipes ArenaHub tables) | `.venv/bin/python -m app.seed` |
| Database created before migrations existed (API says revision `none`) | `.venv/bin/python -m app.seed` to start over, **or**, to keep its data, check `alembic -c alembic.ini check` reports no differences and then `alembic -c alembic.ini stamp head` |
| Adding a model change | edit `app/models.py`, then `alembic -c alembic.ini revision --autogenerate -m "describe it"`, review the file, `upgrade head`, commit it |

Tests use isolated in-memory SQLite (`ARENAHUB_ENV=test`, which skips the startup check). Migration
tests also run against PostgreSQL when `ARENAHUB_TEST_POSTGRES_URL` points at a **throwaway** database:

```bash
ARENAHUB_TEST_POSTGRES_URL=postgresql+psycopg://postgres@127.0.0.1:5432/arenahub_test .venv/bin/python -m pytest -q
```

## Testing from a phone

Open `http://<laptop-ip>:3000` on a phone on the same Wi-Fi. Watching works as is: video goes through the
app's own address (`/media/...`). Only RTMP/SRT need the LAN IP: start the API with
`ARENAHUB_PUBLIC_RTMP_URL=rtmp://<laptop-ip>:1935/live` and `ARENAHUB_PUBLIC_SRT_HOST=srt://<laptop-ip>:8890`.

### Broadcasting from a phone's browser (camera)

Browsers only allow the camera on `https://` (or `localhost`), so run the frontend over HTTPS:

```bash
pnpm dev:https        # https://<laptop-ip>:3443, self-signed certificate
```

Open `https://<laptop-ip>:3443/studio/<channel>` on the phone, accept the certificate warning once
("Advanced → Proceed"), then **Start camera → Go live**. Signalling goes through the app's address; the
video itself flows over UDP 8189 straight to MediaMTX, so the laptop's firewall must allow it.

### Streaming from a phone with Larix Broadcaster (tested on Android)

1. Start the API with the RTMP address set to the laptop's LAN IP, e.g.
   `ARENAHUB_PUBLIC_RTMP_URL=rtmp://192.168.0.144:1935/live`.
2. On the phone, open the studio (`http://<laptop-ip>:3000/studio/<channel>`) → **OBS / encoder** tab →
   copy **Full URL · phone apps** and paste it into Larix → Settings → Connections → URL.
   Only that connection should be ticked.
3. **Allow Larix on the local network.** Recent Android versions ask apps for permission before they can
   reach devices on your Wi-Fi (Settings → Apps → Larix Broadcaster → Permissions → *Nearby devices* /
   *Local network*). Without it Larix shows **"connection timeout"** even though the phone's browser can
   open the site, and nothing appears in the MediaMTX log.
4. Larix sends AAC audio, so viewers automatically get the stable HLS mode (~3–5 s) to keep sound.

## Live updates (WebSocket)

Pages refresh themselves when data changes instead of polling: `ws://<host>/api/v1/ws` (proxied by Vite in dev).
Messages are JSON:

| Client sends | Server replies |
|---|---|
| `{"action": "auth", "token": "<access token>"}` (optional, first) | `{"type": "authed", "signed_in": true}` |
| `{"action": "subscribe", "topic": "tournament:3"}` | `{"type": "subscribed", …}` or `{"type": "error", …}` |
| `{"action": "ping"}` | `{"type": "pong"}` |

Topics: `user:<id>` (your notifications; needs `auth`), `tournament:<id>` (drafts: organizer/admin only),
`match:<id>` (same rule as its tournament), `channel:<slug>`, `channels`. A match change also signals its
tournament and any channel linked to it, so stream overlays follow the live score. Events are only `{"topic", "type": "changed" | "status"}`; the page then refetches
through the REST API, so permissions live in one place. Commits are detected with SQLAlchemy session hooks
(`app/realtime.py`); stream live/viewer changes come from one shared MediaMTX poll that runs only while someone
watches. The hub is in-process: with several API servers, fan out through Redis pub/sub.

## Production notes
- The ready-made setup is Docker Compose: [`deploy/README.md`](../deploy/README.md). It runs this API in
  [`Dockerfile`](Dockerfile), migrating on start. The first admin on an empty site comes from
  `python -m app.make_admin <email>` after that person signs up.
- Reverse proxies must pass WebSocket upgrades for `/api/v1/ws` (nginx: `proxy_set_header Upgrade $http_upgrade;
  proxy_set_header Connection "upgrade";`).
- Serve everything from one HTTPS origin; the browser then never mixes http media into an https page.
  A complete example is [`deploy/nginx.conf.example`](../deploy/nginx.conf.example) (app, API, WebSocket,
  WHIP/WHEP, HLS and replays) with [`deploy/mediamtx.production.yml`](../deploy/mediamtx.production.yml).
- WebRTC media doesn't go through nginx: open UDP 8189 and set `webrtcAdditionalHosts` to the server's public
  IP/hostname. Add a TURN server (`webrtcICEServers2`, e.g. coturn) for viewers and phones behind strict NATs or
  mobile networks; without it they fall back to HLS (viewers) or fail to publish (browser studio).
- Never expose port 9997 (control API). It bypasses the auth hook by design.
- Run uvicorn with `--proxy-headers --forwarded-allow-ips=127.0.0.1` behind nginx, or every visitor shares
  the proxy's address and its write and sign-in limits. `--timeout-keep-alive 30` keeps connections open
  across live updates.
- One API process serves about 200 viewers on a busy live match with every goal on screen within a
  second; see [`loadtest/README.md`](../loadtest/README.md). It runs at most `ARENAHUB_MAX_CONCURRENT_REQUESTS`
  (32) requests at once and queues the rest, below its 40 worker threads and 40 database connections.
