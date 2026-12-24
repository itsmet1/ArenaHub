# 3. Database schema and relationships

- **DBMS:** PostgreSQL 17 (development can also use SQLite; the same migrations build both).
- **Access layer:** SQLAlchemy 2 ORM models in `backend/app/models.py`.
- **Schema changes:** only through Alembic migrations in `backend/alembic/versions/`. The API refuses to
  start if the database is not at the latest migration.
- **Exact DDL:** [schema.sql](schema.sql), generated from the migrations.

Every table has a surrogate primary key `id` (auto-increment integer), except `tournament_follows`, keyed by its (user, tournament) pair. Timestamps are stored with time
zone (`timestamptz`, UTC).

## Tables

### users
Everyone who signs in. The role decides what they may do.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| name | varchar(100) | no | | display name |
| username | varchar(30) | no | unique | used to invite players |
| email | varchar(255) | no | unique | sign-in |
| password_hash | varchar(255) | no | | bcrypt; the password itself is never stored |
| role | enum `role` | no | default `viewer` | admin, organizer, captain, player, scorer, viewer |
| is_active | boolean | no | default true | admins can disable an account |
| created_at | timestamptz | no | now | |

### tournaments
| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| name | varchar(150) | no | | |
| sport | varchar(50) | no | | football, cricket, valorant, … |
| category | varchar(20) | no | default `sports` | sports or esports |
| format | enum `tournamentformat` | no | | knockout, league, or groups (groups, then a knockout) |
| status | enum `tournamentstatus` | no | default `draft` | see lifecycle below |
| start_date, end_date | varchar(20) | yes | | ISO date |
| venue | varchar(150) | yes | | |
| max_teams | integer | no | default 8 | |
| min_squad, max_squad | integer | no | default 1, 20 | squad size limits |
| rules | text | yes | | |
| points_win, points_draw, points_loss | integer | no | default 3, 1, 0 | league table points (cricket: 2, 1, 0 set by the API) |
| overs_per_innings | integer | yes | | cricket only (1–50, API default 20); NULL for other sports |
| group_count, advance_per_group | integer | yes | | groups format only (2–8 groups, 1–4 go through from each; API defaults 2 and 2) |
| organizer_id | integer | no | FK → users.id | owner |
| hidden_at | timestamptz | yes | | set while an admin has hidden it (then only its organizer and admins see it) |
| hidden_by_id | integer | yes | FK → users.id | the admin who hid it |
| hidden_reason | varchar(300) | yes | | shown to the organizer |
| champion_team_id | integer | yes | FK → teams.id | set when a knockout final is decided |
| created_at | timestamptz | no | now | |

### teams
Holds both **reusable teams** (`tournament_id` NULL, built once by a captain) and **registrations**
(a copy of a reusable team entered into one tournament).

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| tournament_id | integer | yes | FK → tournaments.id | NULL = reusable team |
| source_team_id | integer | yes | FK → teams.id | registration: the reusable team it came from |
| name | varchar(100) | no | | |
| captain_id | integer | no | FK → users.id | |
| status | enum `teamstatus` | no | default `pending` | organizer's review decision |
| review_note | text | yes | | message to the captain |
| group_label | varchar(2) | yes | | groups format: the group the team was drawn into ("A", "B", …) |
| created_at | timestamptz | no | now | |

### players
Squad members of a team.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| team_id | integer | no | FK → teams.id | |
| user_id | integer | yes | FK → users.id | linked account; NULL = name-only member |
| name | varchar(100) | no | | |
| jersey_number | integer | yes | | |
| position | varchar(50) | yes | | |
| member_status | varchar(20) | no | default `accepted` | pending, accepted, declined (invitation answer) |

### matches
Fixtures for every format. In knockouts the bracket is a linked list via `next_match_id`. In the groups format,
group matches carry their `group_label`; knockout matches have none and start with empty slots that name
where they are filled from.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| tournament_id | integer | no | FK → tournaments.id | |
| round | integer | no | | 1 = first round / matchday 1 |
| round_name | varchar(50) | no | | "Quarter-finals", "Matchday 3", … |
| position | integer | no | | order within the round |
| home_team_id, away_team_id | integer | yes | FK → teams.id | NULL = not decided yet (TBD) |
| home_score, away_score | integer | yes | | NULL until played; runs in cricket |
| winner_team_id | integer | yes | FK → teams.id | knockout winner (incl. penalties) |
| status | enum `matchstatus` | no | default `scheduled` | scheduled → live → finished → completed (only completed counts for bracket and standings) |
| is_bye | boolean | no | default false | team advances without playing |
| scheduled_at | varchar(30) | yes | | ISO 8601 with UTC offset, e.g. `2026-12-16T15:00+06:00` |
| venue | varchar(150) | yes | | |
| scorer_id | integer | yes | FK → users.id | the assigned scorer |
| next_match_id | integer | yes | FK → matches.id | knockout: where the winner goes |
| next_slot | varchar(4) | yes | | `home` or `away` in the next match |
| version | integer | no | default 0 | optimistic lock: +1 per change; clients send it as `If-Match` |
| period | varchar(20) | yes | | current period, e.g. "2nd half", "Map 2" |
| clock_seconds | integer | no | default 0 | match clock time banked while stopped |
| clock_started_at | timestamptz | yes | | set while the clock runs (time = clock_seconds + now − clock_started_at) |
| started_at, finished_at | timestamptz | yes | | when the scorer started / ended the match |
| home_wickets, away_wickets | integer | yes | | cricket: wickets lost (0–10) |
| home_balls, away_balls | integer | yes | | cricket: legal balls faced (18.3 overs = 111) |
| batted_first_team_id | integer | yes | FK → teams.id | cricket: who batted first |
| no_result | boolean | no | default false | cricket league: abandoned (tie points, left out of NRR) |
| group_label | varchar(2) | yes | | groups format: the group of a group match; NULL = knockout match |
| home_from, away_from | varchar(3) | yes | | groups format: where an empty knockout slot is filled from ("A1" = Group A winner) |

### match_events
The live timeline of a match. Append-only: undo sets `voided_at`; the score is recomputed from the
events that are not voided.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| match_id | integer | no | FK → matches.id, indexed, **ON DELETE CASCADE** | |
| seq | integer | no | unique with match_id | 1, 2, 3, … per match |
| kind | varchar(20) | no | | checked by the sport's rules: goal, own_goal, yellow, red, map_win, point, period |
| team_id | integer | yes | FK → teams.id | the team the event is for |
| player_id | integer | yes | FK → players.id, **ON DELETE SET NULL** | |
| player_name | varchar(100) | yes | | copied from the roster so it survives squad edits |
| value | integer | no | default 1 | points (basketball 1/2/3) |
| minute | integer | yes | | taken from the match clock |
| period | varchar(20) | yes | | period at the time of the event |
| client_id | varchar(64) | yes | unique with match_id | set by the scorer's device; a re-sent event is stored once |
| created_by_id | integer | yes | FK → users.id | |
| created_at | timestamptz | no | now | |
| voided_at | timestamptz | yes | | set = undone |
| voided_by_id | integer | yes | FK → users.id | |

### notifications
| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| user_id | integer | no | FK → users.id, indexed | recipient |
| type | varchar(40) | no | | e.g. team_registered, team_invitation, scorer_assigned, time_changed, match_live, match_finished, result_available, knockout_draw, champion, tournament_hidden, tournament_unhidden |
| message | text | no | | |
| link | varchar(200) | yes | | page to open |
| is_read | boolean | no | default false | |
| created_at | timestamptz | no | now | |

### audit_log
Who changed what, and what it was before. Append-only: the application never updates or deletes a row.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| actor_id | integer | yes | FK → users.id (ON DELETE SET NULL), indexed | who made the change |
| action | varchar(40) | no | indexed | e.g. tournament.updated, team.reviewed, match.result_corrected, user.role_changed, tournament.hidden |
| entity | varchar(20) | no | | tournament, team, match, user or channel |
| entity_id | integer | yes | | the changed row (kept after a draft is deleted) |
| tournament_id | integer | yes | FK → tournaments.id (ON DELETE SET NULL), indexed | the tournament it belongs to, if any |
| summary | text | no | | one line, e.g. "CS Dept v Mech (Campus Cup): result corrected, 2–1 → 2–2" |
| before, after | jsonb (json on SQLite) | yes | | only the fields that changed |
| created_at | timestamptz | no | now | |

### tournament_follows
A user following a tournament, to be sent its fixtures, live matches, results and champion.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| user_id | integer | no | PK, FK → users.id (ON DELETE CASCADE) | follower |
| tournament_id | integer | no | PK, FK → tournaments.id (ON DELETE CASCADE), indexed | followed tournament |
| created_at | timestamptz | no | now | |

### channels
A live-video channel. One channel = one ingest path `live/<slug>` on the media server.

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| slug | varchar(64) | no | unique | public address `/live/<slug>` |
| title | varchar(120) | no | | |
| sport | varchar(20) | no | default `football` | |
| description | text | no | default "" | |
| home_team, away_team | varchar(40) | no | default "" | scoreboard overlay (typed in the studio) |
| home_score, away_score | integer | no | default 0 | overlay |
| clock_label | varchar(20) | no | default "" | overlay, e.g. "63'" or "HT" |
| scoreboard_visible | boolean | no | default true | |
| stream_key | varchar(64) | no | random | secret the encoder publishes with; rotatable |
| owner_id | integer | no | FK → users.id, indexed | |
| match_id | integer | yes | FK → matches.id, indexed, **ON DELETE SET NULL** | the match being shown |
| record | boolean | no | default true | keep recordings for replays |
| created_at, updated_at | timestamptz | no | now | |
| last_live_at | timestamptz | yes | | |
| stopped_at | timestamptz | yes | | set when the stream is stopped; publishing is refused until it is resumed |

### refresh_tokens
One row per issued refresh token (keeps users signed in; access tokens last 15 minutes).

| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| user_id | integer | no | FK → users.id, indexed | |
| token_hash | varchar(64) | no | unique | SHA-256 of the token; the token itself is never stored |
| family_id | varchar(32) | no | indexed | all tokens of one sign-in |
| created_at, expires_at | timestamptz | no | | 14-day lifetime |
| rotated_at | timestamptz | yes | | replaced by a newer token |
| revoked_at | timestamptz | yes | | session ended (logout, password reset, replay detected) |

### password_reset_tokens
| Column | Type | Null | Key / default | Notes |
|---|---|---|---|---|
| id | integer | no | PK | |
| user_id | integer | no | FK → users.id, indexed | |
| token_hash | varchar(64) | no | unique | SHA-256 |
| created_at, expires_at | timestamptz | no | | 30-minute lifetime |
| used_at | timestamptz | yes | | one use only |

## Relationships

| # | From (child) | To (parent) | Cardinality | Meaning | On delete of parent |
|---|---|---|---|---|---|
| 1 | tournaments.organizer_id | users | many → 1 | a user organizes many tournaments | blocked (accounts are disabled, not deleted) |
| 2 | tournaments.champion_team_id | teams | 0..1 → 1 | the winning team | blocked |
| 3 | teams.tournament_id | tournaments | many → 0..1 | registrations of a tournament | app deletes them with the tournament (drafts only) |
| 4 | teams.source_team_id | teams | many → 0..1 | registration copied from a reusable team | app sets NULL |
| 5 | teams.captain_id | users | many → 1 | a captain leads many teams | blocked |
| 6 | players.team_id | teams | many → 1 | squad of a team | app deletes players with the team |
| 7 | players.user_id | users | many → 0..1 | squad member's account | blocked |
| 8 | matches.tournament_id | tournaments | many → 1 | fixtures of a tournament | app deletes them with the tournament |
| 9 | matches.home_team_id / away_team_id / winner_team_id | teams | many → 0..1 | who plays / who won | blocked |
| 10 | matches.scorer_id | users | many → 0..1 | assigned scorer | blocked |
| 11 | matches.next_match_id | matches | many → 0..1 | knockout bracket (2 matches feed 1) | app clears before resetting fixtures |
| 12 | notifications.user_id | users | many → 1 | inbox | blocked |
| 13 | channels.owner_id | users | many → 1 | channel owner | blocked |
| 14 | channels.match_id | matches | many → 0..1 | match shown on the stream | **database sets NULL** |
| 15 | refresh_tokens.user_id | users | many → 1 | sign-in sessions | blocked |
| 16 | password_reset_tokens.user_id | users | many → 1 | reset links | blocked |
| 17 | match_events.match_id | matches | many → 1 | timeline of a match | **database deletes the events** |
| 18 | match_events.team_id | teams | many → 0..1 | team the event counts for | blocked |
| 19 | match_events.player_id | players | many → 0..1 | player credited | **database sets NULL** (name kept in player_name) |
| 20 | match_events.created_by_id / voided_by_id | users | many → 0..1 | who recorded / undid it | blocked |
| 21 | matches.batted_first_team_id | teams | many → 0..1 | cricket: side that batted first | blocked |
| 22 | tournament_follows.user_id | users | many → 1 | tournaments a user follows | **database deletes the follows** |
| 23 | tournament_follows.tournament_id | tournaments | many → 1 | a tournament's followers | **database deletes the follows** (the app too) |
| 24 | tournaments.hidden_by_id | users | many → 0..1 | the admin who hid it | blocked |
| 25 | audit_log.actor_id | users | many → 0..1 | who made the change | **database sets NULL** (the entry stays) |
| 26 | audit_log.tournament_id | tournaments | many → 0..1 | a tournament's history | **database sets NULL** (the entry stays) |

"Blocked" = the foreign key has no ON DELETE rule, so the database refuses to delete a parent that is
still referenced. The application never deletes users (it disables them), which keeps history intact.

**Many-to-many relationships** are resolved through tables: users ↔ teams through `players` (a user can
play in many teams, a team has many users), teams ↔ tournaments through registration rows in `teams`, and
users ↔ tournaments (following) through `tournament_follows`.

## Enumerations

| Type | Values |
|---|---|
| role | admin, organizer, captain, player, scorer, viewer |
| tournamentformat | knockout, league, groups |
| tournamentstatus | draft, registration_open, registration_closed, in_progress, completed |
| teamstatus | pending, approved, rejected, changes_requested |
| matchstatus | scheduled, live, finished, completed |

### Tournament lifecycle
```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> registration_open: organizer opens registration
    registration_open --> registration_closed: organizer closes
    registration_closed --> registration_open: reopen
    registration_closed --> in_progress: fixtures generated
    in_progress --> registration_closed: fixtures reset (no results yet)
    in_progress --> completed: final played / all matches done
    completed --> [*]
```

### Match lifecycle
```mermaid
stateDiagram-v2
    [*] --> scheduled
    scheduled --> live: scorer starts
    live --> finished: scorer ends the match
    finished --> live: scorer reopens
    finished --> completed: organizer confirms
    scheduled --> completed: result entered directly (e.g. cricket)
    completed --> [*]
```

A completed result can still be corrected while the next knockout match has not started.

### Team registration review
```mermaid
stateDiagram-v2
    [*] --> pending: captain registers
    pending --> approved: organizer approves
    pending --> rejected: organizer rejects
    pending --> changes_requested: organizer asks for changes
    changes_requested --> pending: captain edits and resubmits
```

<a id="roles"></a>
### Roles and what they may change

| Action | Admin | Organizer | Captain | Player | Scorer | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| Create a tournament | ✓ | ✓ | | | | |
| Review teams, generate fixtures, assign scorers | ✓ | own | | | | |
| Create teams, invite players, register | ✓ | | ✓ | | | |
| Accept / decline a team invitation | | | | ✓ | | ✓ (becomes player) |
| Score a match live (start, events, undo, clock, finish) | ✓ | own | | | assigned only | |
| Enter or correct a result directly | ✓ | own | | | assigned only | |
| Confirm a live-scored result | ✓ | own | | | | |
| Stop a stream | ✓ | own channel or own match's streams | | | own channel | |
| Create and run a stream channel | ✓ | ✓ | | | ✓ | |
| Change roles, disable accounts | ✓ | | | | | |
| Hide / unhide any tournament; read the whole audit log | ✓ | | | | | |
| Read a tournament's history (audit log) | ✓ | own | | | | |
| Follow a tournament (not drafts or hidden ones) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

All checks run on the server (`backend/app/security.py` and the routers).

## Indexes and constraints

| Table | Index / constraint | Purpose |
|---|---|---|
| users | unique `email`, unique `username` | sign-in; invitations by username |
| match_events | unique (`match_id`, `seq`), unique (`match_id`, `client_id`); index `match_id` | ordered timeline; idempotent re-sends |
| channels | unique `slug`; index `owner_id`, `match_id` | public URL; "my channels"; streams of a tournament |
| notifications | index `user_id` | inbox and unread count |
| audit_log | index `actor_id`, `tournament_id`, `action` | a person's or a tournament's history; filter by kind of change |
| tournament_follows | primary key (`user_id`, `tournament_id`); index `tournament_id` | one follow per user per tournament; a tournament's followers and their count |
| refresh_tokens | unique `token_hash`; index `user_id`, `family_id` | token lookup; revoke a whole session |
| password_reset_tokens | unique `token_hash`; index `user_id` | |

Rules enforced by the application (not expressible as simple constraints): squad size between
`min_squad` and `max_squad`; fixtures need at least 2 approved teams and only approved teams get them;
a result can be entered only when both teams are known; a drawn knockout match must name the winner
(penalties); a knockout result can't change once the next-round match is played; kick-off times must
include a UTC offset; a live event needs the current `version` (`If-Match`); fixtures can't be reset once
any match has started.

## Normalisation

The schema is in third normal form: every non-key column depends only on its table's key. Derived data
is not stored: the league table (points, goal difference, net run rate, top teams) is computed from completed `matches` when
requested (`backend/app/services/standings.py`). The one deliberate copy is a **registration** in
`teams`: it freezes the squad entered into a tournament, so later edits to the reusable team don't change
past tournaments. For a live-scored match, `matches.home_score`/`away_score` are a cached projection of
`match_events`, rewritten in the same transaction as every event (`backend/app/services/scoring.py`), and
`match_events.player_name` keeps the name if the squad row is later replaced.

## Migration history

| Revision | What it did |
|---|---|
| 0001_baseline | users, tournaments, teams, players, matches, notifications, channels |
| 0002_usernames_teams | usernames; reusable teams (`source_team_id`, nullable `tournament_id`); player accounts and invitations |
| 0003_player_role | the `player` role |
| 0004_auth_tokens | refresh_tokens, password_reset_tokens |
| 0005_channel_match | channels.match_id (stream linked to a match) |
| 0006_live_scoring | match_events; matches.version, period, clock, started/finished times; `live` and `finished` match statuses |
| 0007_channel_stop | channels.stopped_at (stop stream) |
| 0008_cricket | tournaments.overs_per_innings (20 for existing cricket tournaments); matches wickets, balls, batted_first_team_id, no_result |
| 0009_group_stage | `groups` format; tournaments.group_count, advance_per_group; teams.group_label; matches.group_label, home_from, away_from |
| 0010_follows | tournament_follows (who follows which tournament) |
| 0011_moderation | audit_log; tournaments.hidden_at, hidden_by_id, hidden_reason |
