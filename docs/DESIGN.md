# ArenaHub: design notes

Material for the SE lab report. The diagrams are written in Mermaid, which GitHub renders automatically. You can also paste them into https://mermaid.live to export images.

## 1. Entity relationship diagram

> **Outdated.** This early ERD predates reusable teams, player accounts, streaming channels and login
> sessions. The current ERD, full schema and architecture are in [architecture/](architecture/README.md).

```mermaid
erDiagram
    USER ||--o{ TOURNAMENT : organizes
    USER ||--o{ TEAM : captains
    USER ||--o{ MATCH : "scores (assigned)"
    USER ||--o{ NOTIFICATION : receives
    TOURNAMENT ||--o{ TEAM : has
    TOURNAMENT ||--o{ MATCH : has
    TEAM ||--o{ PLAYER : "squad of"
    TEAM ||--o{ MATCH : "plays home/away"
    MATCH |o--o| MATCH : "winner goes to (knockout)"

    USER {
        int id PK
        string name
        string email UK
        string password_hash
        enum role "admin|organizer|captain|scorer|viewer"
        bool is_active
    }
    TOURNAMENT {
        int id PK
        string name
        string sport
        string category "sports|esports"
        enum format "knockout|league|groups"
        enum status
        int max_teams
        int min_squad
        int max_squad
        int points_win
        int points_draw
        int points_loss
        int organizer_id FK
        int champion_team_id FK
    }
    TEAM {
        int id PK
        int tournament_id FK
        int captain_id FK
        string name
        enum status "pending|approved|rejected|changes_requested"
        string review_note
    }
    PLAYER {
        int id PK
        int team_id FK
        string name
        int jersey_number
        string position
    }
    MATCH {
        int id PK
        int tournament_id FK
        int round
        string round_name
        int home_team_id FK
        int away_team_id FK
        int home_score
        int away_score
        int winner_team_id FK
        enum status "scheduled|completed"
        bool is_bye
        string scheduled_at
        int scorer_id FK
        int next_match_id FK
        string next_slot "home|away"
    }
    NOTIFICATION {
        int id PK
        int user_id FK
        string type
        string message
        bool is_read
    }
```

## 2. Use cases

```mermaid
flowchart LR
    Admin([Admin])
    Org([Organizer])
    Cap([Team Captain])
    Sc([Scorer])
    View([Viewer])

    Admin --- UC1[Manage user roles]
    Org --- UC2[Create tournament]
    Org --- UC3[Open / close registration]
    Org --- UC4[Review teams]
    Org --- UC5[Generate fixtures]
    Org --- UC6[Schedule match & assign scorer]
    Cap --- UC7[Register team + squad]
    Cap --- UC8[Edit pending team]
    Sc --- UC9[Enter / correct result]
    View --- UC10[View fixtures, bracket, table]
    Cap --- UC10
    Org --- UC9
    UC9 -.includes.-> UC11[Advance bracket / recalc table]
    UC4 -.includes.-> UC12[Notify captain]
```

## 3. State diagrams

### Tournament

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> registration_open : organizer opens
    registration_open --> registration_closed : organizer closes
    registration_closed --> registration_open : organizer reopens
    registration_closed --> in_progress : fixtures generated
    in_progress --> registration_closed : fixtures reset (no results yet)
    in_progress --> completed : final / last league match confirmed
    completed --> [*]
```

### Team registration

```mermaid
stateDiagram-v2
    [*] --> pending : captain submits
    pending --> approved
    pending --> rejected
    pending --> changes_requested
    changes_requested --> pending : captain edits & resubmits
    approved --> [*]
    rejected --> [*]
```

## 4. Sequence: entering a knockout result

```mermaid
sequenceDiagram
    actor S as Scorer
    participant UI as React app
    participant API as FastAPI
    participant DB as Database
    S->>UI: Enter 2–1, confirm
    UI->>API: POST /api/v1/matches/{id}/result (JWT)
    API->>API: Check user is the assigned scorer
    API->>DB: Save score, winner
    API->>DB: Put winner in next match slot
    API->>DB: Create "result available" notifications
    API-->>UI: Updated match
    UI-->>S: Bracket shows winner advancing
```

## 5. Algorithms

**Knockout seeding.** The bracket size is the next power of two at or above the team count. Seeds are placed in standard bracket order (8 teams: 1v8, 4v5, 2v7, 3v6), so seeds 1 and 2 can only meet in the final. Empty slots are byes, which always fall to the top seeds. A bye winner moves on automatically.

**League (round robin, circle method).** Fix one team and rotate the rest each matchday. With an odd number of teams, one team rests each matchday. For home and away, a second half repeats every fixture with the sides swapped.

**Table order.** Teams are ranked by points, then goal difference, then goals scored, then name.
Cricket tables are ranked by points, then net run rate, then wins, then name.

**Groups, then a knockout.** Teams are dealt into G groups in a snake (A B C D, then D C B A), in
registration order or shuffled, so the first-registered (or luckiest) teams are spread across groups.
Each group plays a round robin (circle method); matchday N holds every group's Nth round. The knockout is
created at the same time with labelled empty slots ("A1" = Group A winner). Placement: qualifiers are
seeded by finishing place, then group (A1, B1, …, A2, B2, …), so winners take the top seeds and any byes;
each later place is then arranged (trying every order, which is cheap for at most 8 groups) so that teams
from one group meet as late as possible: never in the first knockout round, and with two going through only
in the final. When the last group match is completed, each group's table fills the slots. Code:
`backend/app/services/groups.py`.

**Net run rate (cricket).** NRR = runs scored ÷ overs faced − runs conceded ÷ overs bowled, over all
completed matches. Overs are counted in balls (18.3 overs = 111 balls = 18.5 overs), so the division is
exact. A side bowled out counts as having faced its full quota (e.g. 20 overs). No-result matches, and
results entered without overs, are left out. Code: `backend/app/services/nrr.py`.

## 6. API summary

All endpoints are under `/api/v1`. Live streaming endpoints are in `backend/README.md`. Interactive docs are at `/docs`.

| Method | Path | Who |
|---|---|---|
| POST | /auth/register, /auth/login | anyone |
| GET | /auth/me | logged in |
| GET | /users?role= | admin (organizer: scorers only) |
| PATCH | /users/{id}/role, /users/{id}/active | admin |
| GET | /tournaments (`?following=true`: the ones you follow), /tournaments/{id} | anyone (drafts: owner) |
| PUT / DELETE | /tournaments/{id}/follow (follow / unfollow; tournaments carry `followers` and `following`) | logged in (not drafts) |
| POST | /tournaments | organizer |
| PATCH | /tournaments/{id}, /tournaments/{id}/status | owner |
| DELETE | /tournaments/{id} | owner (draft only) |
| GET / POST | /tournaments/{id}/teams | anyone / captain |
| POST / DELETE | /tournaments/{id}/fixtures (knockout, league, or groups + knockout bracket) | owner |
| GET | /tournaments/{id}/matches, /tournaments/{id}/standings (one table per group for the groups format) | anyone |
| GET | /teams/mine | captain |
| GET / PUT / DELETE | /teams/{id} | visible / captain / captain or owner |
| POST | /teams/{id}/review | owner |
| GET | /matches/assigned | scorer |
| PATCH | /matches/{id} | owner |
| POST | /matches/{id}/result | assigned scorer or owner (cricket: runs, wickets, overs, who batted first, no result) |
| GET | /matches/{id} | anyone (drafts: owner) |
| POST | /matches/{id}/start, /events, /events/{eid}/undo, /clock, /finish | assigned scorer or owner |
| POST | /matches/{id}/confirm | owner |
| GET | /tournaments/{id}/stats | anyone |
| GET | /admin/tournaments, /admin/audit-log | admin |
| POST | /admin/tournaments/{id}/hide (reason), /admin/tournaments/{id}/unhide | admin |
| GET | /tournaments/{id}/audit-log | owner |
| GET / POST | /notifications, /notifications/unread-count, /notifications/{id}/read, /notifications/read-all | logged in |
