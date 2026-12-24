# 2. Entity relationship diagram (ERD)

All 12 tables of the ArenaHub database, with every column, key and relationship. Generated from the
models in `backend/app/models.py` and checked against the real PostgreSQL schema ([schema.sql](schema.sql)).

Notation (crow's foot): `||` exactly one, `o|` zero or one, `o{` zero or many. PK = primary key,
FK = foreign key, UK = unique.

```mermaid
erDiagram
    USERS ||--o{ TOURNAMENTS : "organizes"
    USERS ||--o{ TEAMS : "captains"
    USERS |o--o{ PLAYERS : "is account of"
    USERS |o--o{ MATCHES : "scores (assigned)"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ CHANNELS : "owns"
    USERS ||--o{ REFRESH_TOKENS : "signs in with"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "resets with"
    USERS ||--o{ TOURNAMENT_FOLLOWS : "follows"
    USERS |o--o{ AUDIT_LOG : "did (actor)"
    USERS |o--o{ TOURNAMENTS : "hid (admin)"

    TOURNAMENTS |o--o{ TEAMS : "registers"
    TOURNAMENTS ||--o{ MATCHES : "schedules"
    TOURNAMENTS ||--o{ TOURNAMENT_FOLLOWS : "followed through"
    TOURNAMENTS |o--o{ AUDIT_LOG : "history"
    TEAMS |o--o| TOURNAMENTS : "champion of"

    TEAMS ||--o{ PLAYERS : "has squad"
    TEAMS |o--o{ TEAMS : "registered copy of (source_team_id)"
    TEAMS |o--o{ MATCHES : "home team"
    TEAMS |o--o{ MATCHES : "away team"
    TEAMS |o--o{ MATCHES : "winner"
    TEAMS |o--o{ MATCHES : "batted first (cricket)"

    MATCHES |o--o{ MATCHES : "winner advances to (next_match_id)"
    MATCHES |o--o{ CHANNELS : "is streamed on"
    MATCHES ||--o{ MATCH_EVENTS : "timeline of"
    TEAMS |o--o{ MATCH_EVENTS : "scored by"
    PLAYERS |o--o{ MATCH_EVENTS : "credited to"
    USERS |o--o{ MATCH_EVENTS : "recorded / voided by"

    USERS {
        int id PK
        varchar(100) name
        varchar(30) username UK
        varchar(255) email UK
        varchar(255) password_hash "bcrypt"
        enum role "admin | organizer | captain | player | scorer | viewer"
        bool is_active
        timestamptz created_at
    }
    TOURNAMENTS {
        int id PK
        varchar(150) name
        varchar(50) sport "football, cricket, valorant ..."
        varchar(20) category "sports | esports"
        enum format "knockout | league | groups"
        enum status "draft | registration_open | registration_closed | in_progress | completed"
        varchar(20) start_date "nullable"
        varchar(20) end_date "nullable"
        varchar(150) venue "nullable"
        int max_teams
        int min_squad
        int max_squad
        text rules "nullable"
        int points_win
        int points_draw
        int points_loss
        int overs_per_innings "cricket only, nullable"
        int group_count "groups format, nullable"
        int advance_per_group "groups format, nullable"
        int organizer_id FK "-> users"
        timestamptz hidden_at "nullable = visible"
        int hidden_by_id FK "-> users (admin), nullable"
        varchar(300) hidden_reason "nullable"
        int champion_team_id FK "-> teams, nullable"
        timestamptz created_at
    }
    TEAMS {
        int id PK
        int tournament_id FK "-> tournaments; NULL = reusable team"
        int source_team_id FK "-> teams; the reusable team it was registered from"
        varchar(100) name
        int captain_id FK "-> users"
        enum status "pending | approved | rejected | changes_requested"
        text review_note "nullable"
        varchar(2) group_label "groups format: A, B ..."
        timestamptz created_at
    }
    PLAYERS {
        int id PK
        int team_id FK "-> teams"
        int user_id FK "-> users; NULL = name-only squad member"
        varchar(100) name
        int jersey_number "nullable"
        varchar(50) position "nullable"
        varchar(20) member_status "pending | accepted | declined"
    }
    MATCHES {
        int id PK
        int tournament_id FK "-> tournaments"
        int round "1 = first round / matchday 1"
        varchar(50) round_name
        int position "order within the round"
        int home_team_id FK "-> teams, NULL = TBD"
        int away_team_id FK "-> teams, NULL = TBD"
        int home_score "nullable"
        int away_score "nullable; runs in cricket"
        int winner_team_id FK "-> teams, nullable"
        enum status "scheduled | live | finished | completed"
        bool is_bye
        varchar(30) scheduled_at "ISO 8601 with UTC offset"
        varchar(150) venue "nullable"
        int scorer_id FK "-> users, nullable"
        int next_match_id FK "-> matches, knockout only"
        varchar(4) next_slot "home | away"
        int version "optimistic lock, +1 per change"
        varchar(20) period "nullable, e.g. 2nd half"
        int clock_seconds "banked while stopped"
        timestamptz clock_started_at "nullable, set while running"
        timestamptz started_at "nullable"
        timestamptz finished_at "nullable"
        int home_wickets "cricket, nullable"
        int away_wickets "cricket, nullable"
        int home_balls "cricket legal balls, nullable"
        int away_balls "cricket legal balls, nullable"
        int batted_first_team_id FK "-> teams, cricket, nullable"
        bool no_result "cricket league: abandoned"
        varchar(2) group_label "group match; NULL = knockout"
        varchar(3) home_from "empty knockout slot, e.g. A1"
        varchar(3) away_from "e.g. B2 = Group B runner-up"
    }
    MATCH_EVENTS {
        int id PK
        int match_id FK "-> matches, ON DELETE CASCADE"
        int seq "1, 2, 3 ... per match; UK with match_id"
        varchar(20) kind "goal, yellow, map_win, point, run, wide, wicket, period ..."
        int team_id FK "-> teams, nullable"
        int player_id FK "-> players, ON DELETE SET NULL"
        varchar(100) player_name "copied from the roster"
        int value "points, default 1"
        int minute "nullable, from the match clock"
        varchar(20) period "nullable"
        varchar(64) client_id "device id; UK with match_id"
        int created_by_id FK "-> users, nullable"
        timestamptz created_at
        timestamptz voided_at "nullable = undone"
        int voided_by_id FK "-> users, nullable"
    }
    NOTIFICATIONS {
        int id PK
        int user_id FK "-> users"
        varchar(40) type "team_registered, result_available ..."
        text message
        varchar(200) link "nullable"
        bool is_read
        timestamptz created_at
    }
    AUDIT_LOG {
        int id PK
        int actor_id FK "-> users, nullable (SET NULL)"
        varchar(40) action "e.g. match.result_corrected"
        varchar(20) entity "tournament | team | match | user | channel"
        int entity_id "nullable"
        int tournament_id FK "-> tournaments, nullable (SET NULL)"
        text summary
        jsonb before "nullable"
        jsonb after "nullable"
        timestamptz created_at
    }
    TOURNAMENT_FOLLOWS {
        int user_id PK,FK "-> users"
        int tournament_id PK,FK "-> tournaments"
        timestamptz created_at
    }
    CHANNELS {
        int id PK
        varchar(64) slug UK "media path live/{slug}"
        varchar(120) title
        varchar(20) sport
        text description
        varchar(40) home_team "overlay"
        varchar(40) away_team "overlay"
        int home_score "overlay"
        int away_score "overlay"
        varchar(20) clock_label "overlay"
        bool scoreboard_visible
        varchar(64) stream_key "secret"
        int owner_id FK "-> users"
        int match_id FK "-> matches, ON DELETE SET NULL"
        bool record
        timestamptz created_at
        timestamptz updated_at
        timestamptz last_live_at "nullable"
        timestamptz stopped_at "nullable = publishing refused"
    }
    REFRESH_TOKENS {
        int id PK
        int user_id FK "-> users"
        varchar(64) token_hash UK "SHA-256, never the token"
        varchar(32) family_id "one sign-in"
        timestamptz created_at
        timestamptz expires_at
        timestamptz rotated_at "nullable"
        timestamptz revoked_at "nullable"
    }
    PASSWORD_RESET_TOKENS {
        int id PK
        int user_id FK "-> users"
        varchar(64) token_hash UK
        timestamptz created_at
        timestamptz expires_at
        timestamptz used_at "nullable"
    }
```

## Reading the diagram

- **Users and roles.** One `users` table for everyone; the `role` column decides what they may do
  (permission rules are in [3-database-schema.md](3-database-schema.md#roles)).
- **Reusable teams vs registrations.** A captain builds a team once (`tournament_id` NULL) and invites
  players. Registering it for a tournament copies it into a new row with `tournament_id` set and
  `source_team_id` pointing back, so each tournament keeps the squad as it was when registered.
- **Players.** A squad member is either a linked account (`user_id`, invited by username and must
  accept: `member_status`) or just a name typed by the captain (`user_id` NULL).
- **Knockout brackets** are a linked list of matches: `next_match_id` + `next_slot` say where the winner
  goes. League matches leave them NULL.
- **Live scoring.** `match_events` is the match timeline and is append-only: undo sets `voided_at`.
  `matches.home_score`/`away_score` are recomputed from the events that are not voided, and
  `matches.version` goes up with every change so two scorers can't overwrite each other.
- **Groups + knockout.** No separate stage table: a team's and a match's `group_label` say which group
  they're in, knockout matches have none, and `home_from`/`away_from` say which group place fills an empty
  knockout slot ("A1" = Group A winner). Group tables are computed, not stored.
- **Cricket.** Runs go in `home_score`/`away_score`; wickets, legal balls and who batted first sit
  beside them, and the quota is `tournaments.overs_per_innings`. Net run rate is computed from these
  when the table is requested, not stored.
- **Streaming.** A channel belongs to its owner and may show one match (`match_id`); its scoreboard
  then follows that match live. `stopped_at` set = the stream was stopped and may not publish.
- **Following.** `tournament_follows` holds one row per user per tournament they follow (the pair is
  the key). Followers are sent the tournament's news (fixtures, live matches, results, the champion) as
  ordinary `notifications`; the row goes with its tournament or user.
- **Moderation and the audit log.** Hiding is three columns on `tournaments` (`hidden_at` set = hidden),
  not a status, so a hidden tournament keeps its place in the lifecycle. `audit_log` is append-only: one row
  per change, with who did it and the changed fields before and after. Its links to the actor and the
  tournament become NULL if those are ever deleted, so the history outlives them.
- **Sessions.** Tokens are stored only as hashes. All refresh tokens from one sign-in share a
  `family_id`, so replaying an old token can end the whole session.

## Simplified view (for slides)

```mermaid
erDiagram
    USERS ||--o{ TOURNAMENTS : organizes
    USERS ||--o{ TEAMS : captains
    USERS |o--o{ PLAYERS : "plays as"
    TOURNAMENTS |o--o{ TEAMS : registers
    TEAMS ||--o{ PLAYERS : "squad"
    TOURNAMENTS ||--o{ MATCHES : schedules
    TEAMS |o--o{ MATCHES : "home / away / winner"
    USERS |o--o{ MATCHES : "scores"
    MATCHES |o--o{ CHANNELS : "streamed on"
    MATCHES ||--o{ MATCH_EVENTS : "timeline"
    USERS ||--o{ CHANNELS : owns
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ TOURNAMENT_FOLLOWS : follows
    TOURNAMENTS ||--o{ TOURNAMENT_FOLLOWS : "followed through"
    USERS |o--o{ AUDIT_LOG : "did"
    TOURNAMENTS |o--o{ AUDIT_LOG : history
```
