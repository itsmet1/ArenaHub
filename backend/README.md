# ArenaHub backend

FastAPI app for the whole platform: accounts and roles, tournaments, team registration and review,
fixtures (knockout brackets and round-robin leagues), results, standings, notifications, and live video
streaming. All endpoints are under **`/api/v1`**. Design diagrams (ER, use cases, state machines) are in
[`docs/DESIGN.md`](../docs/DESIGN.md).

Three processes run in development:

| Process | Port(s) | What it does |
|---|---|---|
| **Vite** (frontend) | 3000 | React app; proxies `/api` → 8000 |
| **FastAPI** (this folder) | 8000 | Tournaments, teams, fixtures, results, users, notifications; streaming channels and the media server's auth hook |
| **MediaMTX** (`media/`) | 1935 RTMP · 8890 SRT · 8889 WebRTC · 8888 HLS · 9996 replays · 9997 control API (localhost) | Receives, records and serves the video |

```
 OBS ──RTMP/SRT/WHIP──┐                              ┌──WebRTC (WHEP, <1 s)──► viewer
                      ├──► MediaMTX ──(record fMP4)──┤
 Browser ──WHIP───────┘        │                     └──LL-HLS (~2-3 s)──────► viewer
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
.venv/bin/python -m app.seed       # optional: demo data (DELETES all tables, channels included)
.venv/bin/uvicorn app.main:app --reload --port 8000     # or: pnpm dev:api from the repo root
```

Docs: http://localhost:8000/docs · Tests: `.venv/bin/python -m pytest -q`

### Demo accounts (after `app.seed`; password `arena123` for all)

| Role | Email |
|---|---|
| Admin | admin@arenahub.dev |
| Organizer | organizer@arenahub.dev |
| Scorer | scorer@arenahub.dev |
| Viewer | viewer@arenahub.dev |
| Team Captain | cs@arenahub.dev (also mech, eee, civil, arts, business, law, medicine, nova, hexa, rift) |

Seed tournaments: **Campus Cup** (football league with results), **Inter-Dept Cup** (knockout, quarter-finals
part played), **Valorant Campus Open** (esports, registration open, teams awaiting approval).

### Roles

Each user has one role. Sign-up offers only **Viewer** or **Team Captain**; an admin hands out Organizer and
Scorer from the users API. Every check runs on the server (`app/security.py`, `app/routers/`).

| Action | Admin | Organizer | Captain | Scorer | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| View tournaments, fixtures, bracket, table | ✓ | ✓ | ✓ | ✓ | ✓ |
| Create a tournament | ✓ | ✓ | | | |
| Open/close registration, review teams, generate fixtures, assign scorers | ✓ | own | | | |
| Register a team + squad; edit it while pending | ✓ | | own | | |
| Enter or correct a result | ✓ | own | | assigned only | |
| Change roles, disable accounts | ✓ | | | | |

SQLite (`backend/arenahub.db`) is used by default. Point at PostgreSQL with
`ARENAHUB_DATABASE_URL=postgresql+psycopg://user:pass@localhost/arenahub` (and `pip install psycopg[binary]`).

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
| OBS / phone RTMP | AAC | LL-HLS ~2–3 s (the player switches automatically, because browsers can't play AAC over WebRTC) |

Viewers can toggle **Low latency / Stable** in the player at any time.

## API: streaming

Tournament, team, match, user and notification endpoints are listed in [`docs/DESIGN.md`](../docs/DESIGN.md) §6
and at http://localhost:8000/docs.


| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/channels` | public: live first, with viewer counts. `?mine=true`: your channels (signed in) |
| POST | `/api/v1/channels` | Organizer, Scorer or Admin: you become the owner; returns ingest details |
| GET | `/api/v1/channels/{slug}` | public: scoreboard, playback URLs, live status, owner, `can_manage` |
| PATCH | `/api/v1/channels/{slug}` | owner or admin: title, scoreboard, record flag |
| DELETE | `/api/v1/channels/{slug}` | owner or admin |
| GET | `/api/v1/channels/{slug}/ingest` | owner or admin: RTMP/SRT/WHIP URLs + stream key |
| POST | `/api/v1/channels/{slug}/rotate-key` | owner or admin |
| GET | `/api/v1/channels/{slug}/recordings` | public: replay segments with MP4 URLs |
| POST | `/api/v1/media/auth` | called by MediaMTX only (checks the stream key) |

Signed-in requests send `Authorization: Bearer <token>` from `/api/v1/auth/login`. The stream key is a
separate secret for encoders (OBS / the browser studio) and never appears in public responses.

> **Upgrading an older database:** there are no migrations yet. If the API refuses to start with
> "created by an older ArenaHub version", run `python -m app.seed` (or delete `backend/arenahub.db`).

## Configuration (`ARENAHUB_*` env vars or `backend/.env`)

| Variable | Default | Notes |
|---|---|---|
| `ENV` | `development` | `production` refuses to start without a real `SECRET_KEY` |
| `DATABASE_URL` | `sqlite:///./arenahub.db` | |
| `SECRET_KEY` | dev value | JWT signing key: a random string of 32+ chars in production |
| `ACCESS_TOKEN_MINUTES` | `720` | How long a login lasts |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | JSON list |
| `MEDIAMTX_API_URL` | `http://127.0.0.1:9997` | internal only |
| `MEDIAMTX_PLAYBACK_URL` | `http://127.0.0.1:9996` | internal only |
| `PUBLIC_RTMP_URL` | `rtmp://localhost:1935/live` | what broadcasters see |
| `PUBLIC_SRT_HOST` | `srt://localhost:8890` | |
| `PUBLIC_WEBRTC_URL` | `http://localhost:8889` | WHIP/WHEP base |
| `PUBLIC_HLS_URL` | `http://localhost:8888` | |
| `PUBLIC_PLAYBACK_URL` | `http://localhost:9996` | replay downloads |

To test from a phone on the same Wi-Fi, set the `PUBLIC_*` hosts to your laptop's LAN IP.
Browsers only allow camera/screen capture on `https://` or `localhost`, so for phones as *broadcasters*
use RTMP apps (e.g. Larix Broadcaster) or put the app behind HTTPS.

## Production notes
- Put MediaMTX behind TLS (or a reverse proxy) for WebRTC/HLS; set `webrtcAdditionalHosts` to the public IP and
  open UDP 8189.
- Add a TURN server (`webrtcICEServers2`) for viewers behind strict NATs; the player falls back to HLS otherwise.
- Never expose port 9997 (control API). It bypasses the auth hook by design.
