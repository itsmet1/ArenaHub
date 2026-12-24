# ArenaHub API (v1.0.0)

The web app does everything through this API, and anything else can too. All paths start with `/api/v1`.

- **Full reference:** [`openapi.json`](openapi.json), OpenAPI 3: every endpoint, parameter and response
  schema. Open it in [Swagger Editor](https://editor.swagger.io), or see the same thing live (with "Try it
  out") at `http://localhost:8000/docs` while the API runs.
- **Keeping it current:** after changing an endpoint, run `python -m app.export_openapi` from `backend/`.
  A test fails while the file is out of date.
- **Who may call what** is checked for every endpoint and every kind of user in
  `backend/tests/test_permissions.py`. The tables below come from it.

## The basics

**Signing in.** `POST /auth/login` with `{"email", "password"}` returns an `access_token`. Send it as
`Authorization: Bearer <token>`. It lasts 15 minutes. The response also sets an httpOnly refresh cookie,
and `POST /auth/refresh` swaps that cookie for a new one plus a fresh access token. Each refresh cookie
works once; reusing an old one ends the session. `POST /auth/logout` ends the session.

**Errors** come back as `{"detail": "..."}`. The message can be shown to the user as it is. The status codes:

| Code | Meaning |
|---|---|
| 400 / 422 | The request is wrong: a missing field, or a step that isn't allowed yet (for example, generating fixtures twice) |
| 401 | Not signed in, or the token has expired (refresh it and try again) |
| 403 | Signed in, but this role can't do this |
| 404 | Not found. Hidden and draft tournaments, and everything in them, answer 404 to anyone who may not see them, so their existence doesn't leak |
| 409 | Someone else changed the match first (see `If-Match` below) |
| 413 | The body is over 1 MB |
| 429 | Too many requests: wait for the number of seconds in `Retry-After` |

**Limits.** Changes are capped per minute:
- 120 per signed-in user;
- 600 for live scoring;
- 30 per address for visitors.

Sign-in, sign-up and password reset have their own, stricter limits.

**Live scoring writes** (`/matches/{id}/start|events|undo|clock|finish|confirm`):
- They accept `If-Match: "<version>"`, using the match's `version` field. If the match has changed since,
  the answer is 409, so two scorers never overwrite each other.
- Events carry a `client_id`. Sending the same event twice (a phone retrying after losing signal) records
  it once.

**Times** are ISO 8601:
- Record times (created, hidden, and so on) are in UTC.
- Kick-off times (`scheduled_at`) keep the offset the organizer scheduled in, for example
  `2027-01-15T15:00+06:00`, and must include one when sent. Each viewer's browser shows them in their own
  local time.

## Endpoints

"Owner" means the tournament's organizer, or any admin. "Everyone" includes visitors who aren't signed in.

### Accounts (`auth`, `users`)

| Method | Path | Who | What |
|---|---|---|---|
| POST | `/auth/register` | everyone | Sign up as viewer, player or team captain |
| POST | `/auth/login` | everyone | Sign in |
| POST | `/auth/refresh` | everyone with a refresh cookie | New access token |
| POST | `/auth/logout` | everyone | End the session |
| POST | `/auth/forgot-password` | everyone | Email a reset link (same answer whether or not the account exists) |
| POST | `/auth/reset-password` | holder of a reset link | Set a new password |
| GET | `/auth/me` | signed in | The current account |
| GET | `/users/lookup?username=` | captains, admins | Find players to invite by username |
| GET | `/users` | admins (organizers: `?role=scorer` only) | List accounts |
| PATCH | `/users/{id}/role` | admins | Change someone's role |
| PATCH | `/users/{id}/active` | admins | Disable or re-enable an account |

### Tournaments

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/tournaments` | everyone (`?following=true`: signed in) | List published tournaments |
| POST | `/tournaments` | organizers, admins | Create one (it starts as a draft) |
| GET | `/tournaments/{id}` | everyone | One tournament |
| PATCH | `/tournaments/{id}` | owner | Edit details |
| DELETE | `/tournaments/{id}` | owner | Delete a draft |
| PATCH | `/tournaments/{id}/status` | owner | Move it on: open or close registration, and so on |
| PUT / DELETE | `/tournaments/{id}/follow` | signed in | Follow, unfollow |
| GET | `/tournaments/{id}/teams` | everyone | Registered teams |
| POST | `/tournaments/{id}/teams` | captains, admins | Register a team (it waits for review) |
| POST / DELETE | `/tournaments/{id}/fixtures` | owner | Generate fixtures, or throw them away before any match is played |
| GET | `/tournaments/{id}/matches` | everyone | Fixtures and results |
| GET | `/tournaments/{id}/standings` | everyone | League or group tables |
| GET | `/tournaments/{id}/stats` | everyone | Top scorers and cards |
| GET | `/tournaments/{id}/audit-log` | owner | The tournament's history |

### Teams

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/teams/mine` | captains, admins | The captain's teams and registrations |
| GET | `/teams/memberships` | players, admins | Teams the player is on |
| POST | `/teams` | captains, admins | Build a reusable team; the players get invitations |
| GET | `/teams/{id}` | everyone | One team and its squad |
| PUT | `/teams/{id}` | its captain | Edit it (while its registration is pending) |
| DELETE | `/teams/{id}` | its captain, owner | Withdraw it |
| POST | `/teams/{id}/review` | owner | Approve, reject, or ask for changes, with a note |
| POST | `/teams/invitations/{id}/accept` or `/decline` | the invited player | Answer an invitation |

### Matches and live scoring

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/matches/{id}` | everyone | Score, clock and timeline |
| PATCH | `/matches/{id}` | owner | Time, venue, assigned scorer |
| GET | `/matches/assigned` | scorers, admins | Matches this scorer is assigned to |
| GET | `/matches/player-schedule` | players, admins | The player's upcoming matches |
| POST | `/matches/{id}/result` | assigned scorer, owner | Enter or correct a final result in one go |
| POST | `/matches/{id}/start` | assigned scorer, owner | Go live |
| POST | `/matches/{id}/events` | assigned scorer, owner | Record a goal, card, point, cricket ball… |
| POST | `/matches/{id}/events/{event_id}/undo` | assigned scorer, owner | Take an event back (it stays in the timeline, crossed out) |
| POST | `/matches/{id}/clock` | assigned scorer, owner | Start, stop or set the clock |
| POST | `/matches/{id}/finish` | assigned scorer, owner | Done: the result waits for the organizer |
| POST | `/matches/{id}/confirm` | owner | Make it official: bracket, tables, champion and notices follow |

### Streaming (`channels`)

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/channels` | everyone | Channels, live ones first |
| POST | `/channels` | organizers, scorers, admins | Create one; the answer holds the stream key |
| GET | `/channels/linkable-matches` | organizers, scorers, admins | Fixtures that can be put on a stream |
| GET | `/channels/{slug}` | everyone | One channel: playback addresses, live status, scoreboard |
| PATCH / DELETE | `/channels/{slug}` | its owner, admins | Edit (title, fixture, scoreboard) or delete |
| GET | `/channels/{slug}/ingest` | its owner, admins | RTMP, SRT and WHIP addresses with the key |
| POST | `/channels/{slug}/rotate-key` | its owner, admins | New stream key |
| POST | `/channels/{slug}/stop` | its owner, the linked tournament's owner, admins | Cut the broadcast and refuse it until resumed |
| POST | `/channels/{slug}/resume` | its owner, admins | Allow broadcasting again |
| GET | `/channels/{slug}/recordings` | everyone | Replays |

MediaMTX also calls `POST /media/auth` for every publish and play. It isn't part of the public reference.

### Notifications

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/notifications` | signed in | The bell's list |
| GET | `/notifications/unread-count` | signed in | The number on the bell |
| POST | `/notifications/{id}/read` | its recipient | Mark one read |
| POST | `/notifications/read-all` | signed in | Mark all read |

### Admin

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/admin/tournaments` | admins | Every tournament, drafts and hidden ones too (`q`, `hidden`) |
| POST | `/admin/tournaments/{id}/hide` | admins | Take a tournament down, with a reason the organizer sees |
| POST | `/admin/tournaments/{id}/unhide` | admins | Put it back |
| GET | `/admin/audit-log` | admins | Every recorded change, newest first (`before_id` pages) |
| GET | `/health` | everyone | `{"status", "version", "media_server"}` |

### AI assistant

| Endpoint | Who | What |
|---|---|---|
| `GET /ai/status` | signed in | Whether the assistant is switched on |
| `POST /ai/chat` | signed in | Ask a question, with data the caller may see. 503 when off or unavailable, 429 over 10 a minute or busy, 504 too slow |

## Live updates (WebSocket)

Connect to `/api/v1/ws`:
- **Subscribe:** send `{"action": "subscribe", "topic": "..."}`. Sign in on the socket with
  `{"action": "auth", "token": "<access token>"}`.
- **Messages:** the server sends `{"topic", "type": "changed"}` when something under that topic changes.
  Fetch the changed data again over REST; the socket only signals.
- **Topics:**
  - `match:<id>` and `tournament:<id>`: everyone who may see them;
  - `channels`: the live list;
  - `channel:<slug>`;
  - `user:<id>`: your own bell, after `auth`.

Details: [`backend/README.md`](../../backend/README.md#live-updates-websocket).
