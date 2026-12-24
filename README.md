# ArenaHub

A platform for running a campus sports or esports tournament from start to finish: registration, team
review, fixtures (knockout brackets, leagues, and groups followed by a knockout), live scoring from a phone (including cricket ball by ball),
results, standings (net run rate for cricket), stats,
notifications (follow a tournament to hear its fixtures, live matches, results and champion), live video streaming with a scoreboard overlay that follows the live score, and for admins,
hiding tournaments that break the rules and an audit log of who changed what.

CSE 3422 Software Engineering Laboratory project, United International University. Version 1.0.0
([changelog](CHANGELOG.md)). How to use it: the [user guide](docs/USER_GUIDE.md). How to put it on a
server: [deploy/README.md](deploy/README.md).

| Folder | What it is |
|---|---|
| `src/` | Frontend: React 19, TypeScript, Vite 8, Tailwind 4 |
| `backend/` | API: FastAPI, SQLAlchemy, Alembic (SQLite by default, PostgreSQL supported). See [backend/README.md](backend/README.md) |
| `media/` | MediaMTX media server config (the binary is downloaded separately) |
| `e2e/` | Playwright browser tests |
| `deploy/` | Production: Docker Compose with automatic HTTPS, smoke test, nginx alternative. See [deploy/README.md](deploy/README.md) |
| `docs/` | [User guide](docs/USER_GUIDE.md) (per role), [API overview](docs/api/README.md) and [OpenAPI](docs/api/openapi.json), [database and architecture](docs/architecture/README.md) (ERD, schema, system diagram, repository structure), [implementation plan and status](docs/IMPLEMENTATION_PLAN.md), [design notes](docs/DESIGN.md), [report and presentation outline](docs/REPORT_OUTLINE.md) |

## Run it locally

Needs Node 20+, pnpm, and Python 3.10+ (3.13 tested).

```bash
pnpm install

cd backend
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.seed        # demo data (wipes ArenaHub tables); or: .venv/bin/alembic upgrade head
cd ..
```

Then start these three, each in its own terminal:

```bash
pnpm dev          # web app      http://localhost:3000
pnpm dev:api      # API          http://localhost:8000/docs
pnpm dev:media    # MediaMTX     (download the binary into media/ first, see backend/README.md §2)
```

On Windows use `.venv\Scripts\python` instead of `.venv/bin/python`.

Demo accounts after seeding use the password `arena123`: `admin@arenahub.dev` (see `/admin`), `organizer@arenahub.dev`,
`scorer@arenahub.dev`, `viewer@arenahub.dev` (follows two tournaments: see `/following`), captains such as `cs@arenahub.dev`. The full list is in the
backend README.

### For a presentation

`pnpm demo` starts everything at once for phones on the same Wi-Fi or hotspot, and prints a QR code.
`pnpm demo:check` checks it from the phones' side. See [docs/DEMO.md](docs/DEMO.md).

### From a phone

- **Watch or use the site:** open `http://<laptop-ip>:3000` on the same Wi-Fi.
- **Broadcast with the phone's camera from the browser:** run `pnpm dev:https` and open
  `https://<laptop-ip>:3443`. Browsers only allow the camera over HTTPS, so accept the self-signed
  certificate warning once.
- **Broadcast with an RTMP app** (e.g. Larix): see *Testing from a phone* in the backend README.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q     # API tests (add ARENAHUB_TEST_POSTGRES_URL to also run on PostgreSQL)
pnpm typecheck
pnpm e2e                                        # browser tests; starts its own seeded API and app
PW_CHANNEL=chrome pnpm e2e                      # use the installed Chrome instead of Playwright's Chromium
```

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the API tests on PostgreSQL,
checks the migrations, then runs the typecheck, the build and the browser tests on every push and pull request,
and builds the production containers and checks them with `deploy/smoke_test.py`.

## How it fits together

```
 browser ──http/WebSocket──► Vite (dev) ──/api──────────► FastAPI ──► SQLite / PostgreSQL
                                    └──/media/{webrtc,hls,playback}──► MediaMTX ◄── OBS / phone (RTMP, SRT, WHIP)
```

- Pages update by themselves: the API pushes "something changed" signals over one WebSocket
  (`/api/v1/ws`), and the page refetches what it shows.
- Live scoring: the assigned scorer opens `/scorer/matches/<id>` on a phone and taps goals, cards or points,
  or each cricket ball (events queue up offline and are sent once). Everyone else follows `/matches/<id>` and the stream overlay.
  The organizer confirms the result, which moves the bracket and the table.
- Video: WebRTC for under 1 s of delay, HLS as the fallback that plays everywhere, recordings for replays.
  MediaMTX asks the API before every publish or play.

## Working on the project

- Work on a feature branch, then open a pull request to `main`.
- Database changes need an Alembic migration (`backend/README.md`, *Database migrations*).
- API changes: run `python -m app.export_openapi` from `backend/` to update `docs/api/openapi.json` (a test checks it).
- Note user-visible changes in [`CHANGELOG.md`](CHANGELOG.md).
- Never commit `backend/.env`, databases, recordings or the MediaMTX binary (all git-ignored).
