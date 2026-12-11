# ArenaHub backend + live video streaming

Three processes run in development:

| Process | Port(s) | What it does |
|---|---|---|
| **Vite** (frontend) | 3000 | React app; proxies `/api` → 8000 |
| **FastAPI** (this folder) | 8000 | Channels, stream keys, scoreboard, auth hook for the media server |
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

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Docs: http://localhost:8000/docs · Tests: `.venv/bin/python -m pytest -q`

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

1. Open http://localhost:3000/live → **Go live** → create a channel. You land in the **Studio**.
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

## API (streaming)

| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/channels` | public: live first, with viewer counts |
| POST | `/api/v1/channels` | public: returns `manage_token` **once** + ingest details |
| GET | `/api/v1/channels/{slug}` | public: scoreboard, playback URLs, live status |
| PATCH | `/api/v1/channels/{slug}` | `X-Manage-Token`: title, scoreboard, record flag |
| DELETE | `/api/v1/channels/{slug}` | `X-Manage-Token` |
| GET | `/api/v1/channels/{slug}/ingest` | `X-Manage-Token`: RTMP/SRT/WHIP URLs + key |
| POST | `/api/v1/channels/{slug}/rotate-key` | `X-Manage-Token` |
| GET | `/api/v1/channels/{slug}/recordings` | public: replay segments with MP4 URLs |
| POST | `/api/v1/media/auth` | called by MediaMTX only |

> **Ownership is temporary.** Until user accounts land (implementation plan, Sprint 1), a channel is owned by
> whoever holds its manage token (kept in the creator's browser). Replace `owned_channel` in
> `app/api/channels.py` with an organizer/scorer check, and link channels to matches.

## Configuration (`ARENAHUB_*` env vars or `backend/.env`)

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./arenahub.db` | |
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
