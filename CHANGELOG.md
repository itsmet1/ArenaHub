# Changelog

All notable changes to ArenaHub. Versions follow [Semantic Versioning](https://semver.org): from 1.0.0 on, a
change that breaks the API (`/api/v1`) or needs more than `alembic upgrade head` to update gets a new major
version.

## Unreleased

### AI assistant
- A read-only assistant (`/assistant`, signed-in users): questions about a tournament, recaps and
  announcement drafts, from the tables, results and fixtures the user may see. It can't change anything.
- It runs on a local model through [Ollama](https://ollama.com). Off by default: set
  `ARENAHUB_AI_ENABLED=true`. No database migration.

## 1.0.0 - 2026-12-24

The first release. Everything a campus tournament needs, from sign-up to the champion.

### Tournaments
- Knockout (with byes), league (single or home and away, configurable points), and groups followed by a
  knockout (snake draw, group tables, bracket filled from the groups).
- Football, basketball, esports, generic points, and cricket (overs per innings, net run rate tables).
- Lifecycle: draft → registration open → registration closed → in progress (fixtures made) → completed, with a champion.
- Kick-off times in the organizer's time zone, shown in each viewer's own. Venues, and a scorer per match.

### Teams
- Reusable teams built by captains. Players are invited by username and accept in the bell.
- Registration with squad limits. The organizer approves, rejects or asks for changes, with a note.
- Player page: teams and upcoming matches.

### Live scoring
- Phone-first scorer console: goals, cards and points with the player, a clock and periods, undo, and an
  offline queue that sends everything in order when the signal returns.
- Cricket ball by ball: runs, extras, wickets, the over so far, innings break and the chase.
- Results are confirmed by the organizer, then the bracket advances, tables recompute and followers are
  told. Results can be corrected until the next round is played.
- Public match pages and fixture lists update live over one WebSocket. A goal reaches viewers in about
  0.4 s.
- Tournament stats: top scorers and cards.

### Streaming
- Self-hosted live video through MediaMTX. Broadcast from the browser (camera or screen) or from OBS and
  phone apps (RTMP, SRT, WHIP, with a QR code for phones).
- WebRTC playback in under a second, with HLS as the fallback. Replays kept for 7 days.
- A scoreboard overlay that follows the linked fixture's live score. The organizer can stop a stream when
  confirming its match.

### Accounts, notifications, moderation
- Roles: admin, organizer, scorer, team captain, player, viewer.
- Sessions: a 15-minute access token and a rotating refresh cookie, so a reused one ends the session.
  Password reset by email.
- Follow tournaments: followers hear about fixtures, live matches, results and the champion. The bell
  updates live.
- Admin pages: users and roles, disabling accounts, hiding a tournament with a reason, and an audit log of
  every change (before and after). Organizers see their tournament's History.

### Security
- Write limits per user, for live scoring and per visitor (429 with Retry-After), and a 1 MB body cap.
- Security headers on the API, and a strict Content-Security-Policy on the web app.
- The API refuses to start in production with the development secret, a `*` CORS origin, or http
  addresses.
- Every endpoint is checked against 11 kinds of caller. Refused requests change nothing. Hidden and draft
  tournaments answer exactly like missing ones.

### Accessibility
- WCAG 2.1 AA (axe-core) on 29 pages for every role, on desktop and phone: contrast, accessible names,
  keyboard access to scrolling regions, and a skip link. No page scrolls sideways at 390 px.

### Deployment
- Docker Compose for one server: PostgreSQL, the API (migrates on start), MediaMTX, and Caddy with
  automatic HTTPS. See [`deploy/README.md`](deploy/README.md).
- `python -m app.make_admin` for a new site's first admin, and `deploy/smoke_test.py` to check a running
  site, including a live stream.
- Without a server: `pnpm demo` runs everything on a laptop for phones on the same Wi-Fi, and
  `pnpm demo:check` checks it from the phones' side. See [`docs/DEMO.md`](docs/DEMO.md).

### Documentation
- [User guide](docs/USER_GUIDE.md) per role, [API overview](docs/api/README.md) with the exported
  [OpenAPI description](docs/api/openapi.json), [architecture and database](docs/architecture/README.md),
  and the [report and presentation outline](docs/REPORT_OUTLINE.md).

### Quality
- 497 backend tests (SQLite and PostgreSQL) and 81 browser tests: 22 that run every role end to end, and 59
  for accessibility and phone layouts. CI also builds and checks the production containers on every push.
- A load test: 200 viewers on one live match, with each goal on screen in 0.4 s (p50) and 0.6 s (p95).

### Development history
| Sprint | Dates | Delivered |
|---|---|---|
| 1–3 | 11–15 Dec 2026 | Landing page, auth and roles, tournaments, reusable teams, review, fixtures, standings, streaming, CI |
| 4 | 21 Dec 2026 | Live scoring, match pages, confirming results, stats |
| 5 | 22–23 Dec 2026 | Cricket, groups + knockout, following tournaments, moderation and the audit log |
| 6 | 23–24 Dec 2026 | Security, permission tests, load test, accessibility, deployment kit, documentation |
