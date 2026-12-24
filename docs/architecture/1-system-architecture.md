# 1. System architecture

ArenaHub is a **three-tier web application** with a separate **media server** for live video:

1. **Presentation tier:** a React single-page app in the browser.
2. **Application tier:** a FastAPI (Python) REST + WebSocket API with all business rules and permissions.
3. **Data tier:** a PostgreSQL database.
4. **Media server:** MediaMTX receives, records and serves live video. It asks the API to authorise every
   publish and play.

## System diagram

```mermaid
flowchart LR
    subgraph Clients
        B["Web browser<br/>React SPA<br/>(viewers, captains, organizers, scorers, admins)"]
        ENC["Broadcasters<br/>OBS · phone apps (Larix) · browser studio"]
    end

    subgraph Server["ArenaHub server"]
        RP["Web server / reverse proxy<br/>Vite (dev) · Caddy (production)<br/>one HTTPS origin"]
        subgraph API["FastAPI application (backend/app)"]
            R["Routers<br/>auth · tournaments · teams · matches<br/>users · notifications · channels · ws · admin"]
            S["Services<br/>fixtures · standings · scoring · sport rules · stats<br/>sessions · mailer · notifications · rate limits · media client<br/>audit log · moderation"]
            RT["Realtime hub<br/>WebSocket topics"]
            M["ORM models<br/>SQLAlchemy"]
        end
        DB[("PostgreSQL<br/>12 tables")]
        MTX["MediaMTX media server<br/>RTMP · SRT · WebRTC · HLS · recordings"]
        REC[("Recordings<br/>fMP4 files")]
    end

    subgraph External["External services"]
        SMTP["Email server (SMTP)"]
    end

    B -- "HTTPS: pages, REST /api/v1" --> RP
    B <-- "WebSocket /api/v1/ws<br/>live update signals" --> RP
    B <-- "WebRTC / HLS video<br/>/media/*" --> RP
    RP --> R
    RP --> MTX
    R --> S --> M --> DB
    R --> RT
    M -. "commit hooks" .-> RT
    ENC -- "RTMP :1935 · SRT :8890<br/>WHIP (WebRTC)" --> MTX
    MTX -- "auth hook: may this key publish?" --> R
    S -- "status, recording settings, kick publisher<br/>(control API, localhost)" --> MTX
    MTX --> REC
    S -- "password reset emails<br/>(services/mailer.py)" --> SMTP
```

## Technology stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS 4, React Router 7 | typed components, fast builds, one design system |
| API | FastAPI, Pydantic v2 | automatic validation and OpenAPI docs (`/docs`) |
| Data access | SQLAlchemy 2 ORM, Alembic migrations | database-independent models; versioned schema changes |
| Database | PostgreSQL 17 (SQLite for quick local setup) | relational data with strong integrity |
| Auth | JWT access tokens (15 min) + rotating refresh cookie (httpOnly), bcrypt | short-lived tokens, stolen refresh tokens detected |
| Realtime | WebSockets (in-process hub) | pages update without reloading |
| Video | MediaMTX: RTMP/SRT/WHIP ingest, WebRTC (< 1 s) and HLS playback, fMP4 recordings | self-hosted streaming, no third-party platform |
| Testing | pytest, Playwright, GitHub Actions CI | backend, browser end-to-end, every push |

## Request flow: entering a result

Shows how one action passes through the layers and reaches every open page without a reload.

```mermaid
sequenceDiagram
    actor Scorer
    participant UI as React app
    participant API as FastAPI router (matches)
    participant SV as Service (fixtures)
    participant DB as PostgreSQL
    participant HUB as Realtime hub
    actor Viewer as Viewer's browser

    Scorer->>UI: enters 2–1, presses Confirm result
    UI->>API: POST /api/v1/matches/{id}/result (JWT)
    API->>API: check role: organizer of tournament or assigned scorer
    API->>SV: record_result(match, 2, 1)
    SV->>DB: update match, move winner to next round,<br/>complete tournament if final
    API->>DB: insert notifications for both captains
    API->>DB: COMMIT
    DB-->>HUB: after-commit hook: tournament:{id} changed
    HUB-->>Viewer: {"topic": "tournament:7", "type": "changed"}
    Viewer->>API: GET fixtures / table (normal REST, same permission checks)
    API-->>UI: 200 updated match
```

## Request flow: a live goal (Sprint 4)

The scorer's phone sends each event once (`client_id`) and only if it saw the latest version of the
match (`If-Match`). Offline, events wait in a queue in the phone's storage and are sent when it reconnects.

```mermaid
sequenceDiagram
    actor Scorer as Scorer's phone (/scorer/matches/{id})
    participant API as FastAPI router (matches)
    participant SV as Services (scoring, sport rules)
    participant DB as PostgreSQL
    participant HUB as Realtime hub
    actor Viewer as Viewer (match page / stream overlay)

    Scorer->>API: POST /api/v1/matches/{id}/events<br/>If-Match: 12 · {kind: goal, team, player, client_id}
    API->>SV: add_event(match, event)
    SV->>DB: SELECT match FOR UPDATE
    SV->>SV: version 12 current? sport allows "goal"?
    SV->>DB: insert match_events (seq + 1), recompute score, version = 13
    API->>DB: COMMIT
    DB-->>HUB: after-commit hook: match:{id}, tournament:{id}, channel:{slug} changed
    API-->>Scorer: 201 match (ETag 13)
    HUB-->>Viewer: {"topic": "match:42", "type": "changed"}
    Viewer->>API: GET /api/v1/matches/{id}
    API-->>Viewer: score, clock, timeline
    Note over Scorer,Viewer: measured ~400 ms phone to phone on a laptop (e2e "sprint demo")
```

Ending a match sets it to `finished` and notifies the captains and the organizer. The organizer then
confirms it on the match page: only then does the winner advance, the table change and the result
notifications go out, and the organizer may stop the linked streams in the same step.

## Request flow: going live

```mermaid
sequenceDiagram
    actor Caster as Broadcaster (OBS / phone)
    participant MTX as MediaMTX
    participant API as FastAPI (media auth)
    participant DB as PostgreSQL
    actor Viewer

    Caster->>MTX: publish rtmp://host/live/{slug}?key=…
    MTX->>API: POST /api/v1/media/auth (action=publish, path, key)
    API->>DB: find channel by slug, compare stream key, check not stopped
    API-->>MTX: 2xx allowed (or 401 refused)
    MTX-->>Caster: stream accepted, recording starts
    Viewer->>MTX: WebRTC (WHEP) or HLS via /media/*
    MTX->>API: POST /api/v1/media/auth (action=read)
    API-->>MTX: 200 (watching is public)
    MTX-->>Viewer: video
```

## Deployment

```mermaid
flowchart TB
    U["Users (browser / phone)"] -- "HTTPS 443" --> W["web: Caddy<br/>automatic HTTPS, the built app,<br/>/api → api, /media → mediamtx"]
    E["Encoders (OBS, phones)"] -- "RTMP 1935 · SRT 8890" --> MX
    U -- "WebRTC media 8189" --> MX
    W --> A["api: uvicorn + FastAPI<br/>(one process; migrates on start)"]
    W --> MX["mediamtx<br/>WebRTC · HLS · replays<br/>(HTTP only inside Docker)"]
    A --> P[("db: PostgreSQL 17")]
    MX -- "auth hook" --> A
    MX -. "optional" .-> T["TURN server (coturn)<br/>for strict NATs"]
```

One server runs four containers with Docker Compose ([`docker-compose.prod.yml`](../../docker-compose.prod.yml)).
Only Caddy and the media ports are reachable from outside. Steps, ports and upkeep are in
[`deploy/README.md`](../../deploy/README.md); every push builds the stack in CI and checks it from the outside
([`deploy/smoke_test.py`](../../deploy/smoke_test.py)). Without containers, [`deploy/nginx.conf.example`](../../deploy/nginx.conf.example)
and [`deploy/mediamtx.production.yml`](../../deploy/mediamtx.production.yml) do the same with nginx. In development the Vite dev
server plays Caddy's role (`vite.config.ts`).

## Security design

| Concern | Measure |
|---|---|
| Authentication | bcrypt password hashes; 15-minute JWT; refresh token in an httpOnly cookie, rotated on use; reuse of an old token ends the session |
| Authorisation | role and ownership checked on the server for every request; WebSocket topics use the same rules |
| Brute force | sign-in and password-reset rate limits per account and per client |
| Secrets at rest | refresh/reset tokens stored as SHA-256 hashes; stream keys rotatable |
| Streaming | every publish and play authorised by the API; control API bound to localhost |
| Transport | HTTPS in production; media served under the same origin (no mixed content) |
