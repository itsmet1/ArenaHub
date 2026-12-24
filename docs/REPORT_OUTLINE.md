# Final report and presentation: outline

A skeleton for the CSE 3422 final report and the closing presentation. Each section says what to write and
where the evidence already is in this repository, so nothing has to be rebuilt from memory. Figures are
ready in [`architecture/diagrams/`](architecture/diagrams) (PNG and SVG). Screenshots: run the app with
the demo data (`python -m app.seed`) and capture the pages listed in section 6.

Fill in the `<…>` placeholders.

---

## Part A: the report

### Title page
- ArenaHub: a platform for campus sports and esports tournaments
- CSE 3422 Software Engineering Laboratory, United International University, Trimester `<…>`
- Team: `<name, ID>` for each member. Course teacher: `<…>`. Date of submission.

### Abstract (half a page)
The problem (tournaments run on Google Forms, WhatsApp and spreadsheets), what ArenaHub does, and how it
was built and tested. End with two or three figures, for example:
- 67 API operations;
- 497 backend tests and 81 browser tests;
- a goal on 200 viewers' screens in 0.4 s.

### 1. Introduction
- **1.1 Background:** how inter-department tournaments are run today, and what goes wrong (lost forms,
  disputed scores, no live updates for people not at the ground). The landing page's "Problem" section
  ([`src/components/Problem.tsx`](../src/components/Problem.tsx)) states it in a few lines.
- **1.2 Objectives:** one place for registration → fixtures → live score → result; trustworthy results
  (only assigned scorers, confirmed by the organizer, audited); following from a phone; streaming without
  third-party platforms.
- **1.3 Scope:** what's in, and what's left out ([`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md)
  §1.1–1.4: payments, native apps, the AI helper).

### 2. Requirements
- **2.1 Stakeholders and roles:** admin, organizer, scorer, team captain, player, viewer, visitor.
  The table of who may do what is in [`backend/README.md`](../backend/README.md#roles).
- **2.2 Functional requirements**, grouped:
  - accounts;
  - tournaments and formats;
  - teams and review;
  - fixtures;
  - live scoring;
  - results and standings;
  - notifications and following;
  - streaming;
  - moderation.

  Number them (FR-1 …) so section 7 can refer to them.
- **2.3 Non-functional requirements:**
  - latency: a goal reaches viewers in under 1 s;
  - capacity: 200 viewers per match;
  - security: OWASP basics, rate limits;
  - accessibility: WCAG 2.1 AA;
  - mobile: works at 360 px;
  - availability: deployable on one server.

  Source: [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) §8.
- **2.4 Use cases:** a use-case diagram, plus 3–4 written use cases:
  - organizer runs a knockout;
  - captain registers a team;
  - scorer scores live;
  - admin hides a tournament.

  The case-study browser test (`e2e/app.spec.ts`, "case study") is the main use case, step by step.

### 3. Methodology and project management
- **3.1 Process:** six two-week sprints, each ending in a demo
  ([`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) §11, which lists what each sprint delivered). The
  milestones M1–M6 and how they were met.
- **3.2 Tools:**
  - Git and GitHub: feature branches, pull requests into `main`.
  - GitHub Actions CI: backend tests on SQLite and PostgreSQL, a migration check, the frontend build,
    browser tests, and the production containers.
- **3.3 Team and contributions:** who did what. `git shortlog -sn` gives commit counts; describe the
  areas each member owned.
- **3.4 Risks and how they were handled:** [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) §13, plus
  what actually happened. For example, the load test found two deadlocks before any user did.

### 4. Design
- **4.1 Architecture:** [`architecture/1-system-architecture.md`](architecture/1-system-architecture.md):
  system diagram (`1-system-diagram.png`), technology stack and why each was chosen, request flows.
- **4.2 Data model:** ERD (`5-erd-full.png`, simplified `6-erd-simplified.png`) and the table descriptions in
  [`architecture/3-database-schema.md`](architecture/3-database-schema.md). 13 tables, 11 migrations.
- **4.3 Behaviour:** state diagrams for a tournament (`7-state-tournament.png`), a team registration
  (`8-state-team-review.png`) and a match (`12-state-match.png`). Sequence diagrams for entering a result,
  going live, and a live goal (`2-…`, `3-…`, `11-…`).
- **4.4 Module structure:** backend layers (`9-backend-layers.png`), frontend modules
  (`10-frontend-modules.png`), and [`architecture/4-repository-structure.md`](architecture/4-repository-structure.md).
- **4.5 API design:** REST under `/api/v1`, one WebSocket for "something changed" signals, and optimistic
  locking for live scoring. See [`api/README.md`](api/README.md).
- **4.6 UI design:** [`DESIGN.md`](DESIGN.md) (visual language), phone-first scorer console,
  screenshots.

### 5. Implementation
Explain the interesting parts, not every file:
- **5.1 Fixture generation:**
  - knockout with byes;
  - round robin (circle method), single or home and away;
  - groups with a snake draw, filling the bracket from the group tables.

  Code: `backend/app/services/fixtures.py`, `groups.py`.
- **5.2 Standings and tie-breakers**, and **net run rate** for cricket
  (`services/standings.py`, `nrr.py`). A worked NRR example.
- **5.3 Live scoring:**
  - events (not a stored score) as the source of truth, so undo, the timeline and stats come free;
  - sport rules as data (`services/sports.py`);
  - `version` with `If-Match` against two scorers clashing;
  - a `client_id` so a retry is recorded once;
  - the offline queue on the phone (`src/tournaments/live/useEventQueue.ts`).
- **5.4 Real-time updates:** database commit hooks publish "changed" signals on topics, and clients
  refetch over REST, so permissions stay in one place (`backend/app/realtime.py`).
- **5.5 Streaming:**
  - MediaMTX for ingest and playback;
  - the auth hook checks stream keys;
  - WebRTC with an HLS fallback;
  - the overlay follows the linked fixture.

  See [`backend/README.md`](../backend/README.md#api-streaming).
- **5.6 Security:**
  - bcrypt;
  - short-lived access tokens with a rotating refresh cookie, where reuse means theft;
  - rate limits and the body cap;
  - CSP and security headers;
  - hidden resources answer 404.

  See [`backend/README.md`](../backend/README.md#security).
- **5.7 Accessibility:** contrast tokens, accessible names, the skip link, keyboard paths.

### 6. User interface
One screenshot per main page, with a sentence each:
- landing page;
- tournament list;
- tournament overview with organizer controls;
- team review;
- fixtures;
- bracket;
- league table;
- groups;
- match page while live;
- scorer console (phone);
- cricket pad (phone);
- studio;
- watch page with the overlay;
- following;
- admin users;
- audit log.

The phone versions can come from `A11Y_SHOTS=<folder> pnpm exec playwright test e2e/a11y.spec.ts`.

### 7. Testing
- **7.1 Strategy:** unit and API tests (pytest, on SQLite and PostgreSQL), browser tests (Playwright),
  CI on every push. See [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) §9.
- **7.2 Results:** 497 backend tests and 81 browser tests, all passing (attach a CI run). A table mapping
  the FR numbers from 2.2 to the tests that cover them.
- **7.3 Permission matrix:** every endpoint called as 11 kinds of user; refused calls change nothing
  (`backend/tests/test_permissions.py`). The bug it found: hidden tournaments answered 403 and so revealed
  that they exist.
- **7.4 End-to-end case study:** one knockout from the first click to the champion, with four captains, a
  scorer's phone, a visitor and a follower.
- **7.5 Performance:** [`loadtest/README.md`](../loadtest/README.md): 200 viewers, 0.4 s p50 and 0.6 s p95,
  and the two deadlocks found and fixed.
- **7.6 Accessibility and mobile:** axe-core on 29 pages × 2 screen sizes. Before: 144 contrast
  findings, 56 name mismatches, 1 scroll area without keyboard access. After: 0. Plus 4 phone layouts that were too wide.
- **7.7 Deployment check:** `deploy/smoke_test.py` against the production containers in CI, including a
  real RTMP stream.

### 8. Deployment
- **The demo runs on a laptop** ([`DEMO.md`](DEMO.md)). `pnpm demo` starts everything, and phones on the
  same Wi-Fi or hotspot use it in their browser. `pnpm demo:check` proves that phones can browse, score,
  broadcast a camera and watch, before the presentation.
- **Production is ready but not hosted** ([`deploy/README.md`](../deploy/README.md)):
  - four containers with automatic HTTPS;
  - the ports, backups and updates;
  - CI builds the containers on every push and checks them from outside, including a real stream.

  Moving to a server means choosing a host and a domain, and running one command.

### 9. Discussion
- **9.1 What went well, what was hard.** For example, live latency on phones, WebRTC behind NAT, and
  keeping the permission rules consistent.
- **9.2 Limitations:**
  - one API process: the live hub is in-process;
  - one server;
  - TURN not set up by default;
  - no payments, and no native apps.
- **9.3 Future work:**
  - the AI helper for recaps and Q&A;
  - Redis fan-out for several API servers;
  - more sports;
  - player statistics across tournaments.

### 10. Conclusion
The objectives from 1.2 against what was delivered.

### References
FastAPI, SQLAlchemy, Alembic, React, Vite, Tailwind CSS, Playwright, MediaMTX, Caddy, WCAG 2.1, OWASP
Top 10, ICC playing conditions (net run rate).

### Appendices
- A. Demo accounts and demo data ([`USER_GUIDE.md`](USER_GUIDE.md#trying-it-out-demo-site)).
- B. API reference ([`api/openapi.json`](api/openapi.json)).
- C. User guide ([`USER_GUIDE.md`](USER_GUIDE.md)).
- D. [`CHANGELOG.md`](../CHANGELOG.md).

---

## Part B: the presentation (about 15 minutes + questions)

| # | Slide | Time | Content |
|---|---|---|---|
| 1 | Title | 0:30 | ArenaHub, the team, the course |
| 2 | The problem | 1:00 | Forms, WhatsApp, spreadsheets; disputed scores; nobody off-site knows what's happening |
| 3 | What ArenaHub does | 1:00 | Registration → fixtures → live score → result → champion, plus streaming; the six roles |
| 4 | Architecture | 1:30 | `1-system-diagram.png`: React, FastAPI, PostgreSQL, MediaMTX, one WebSocket |
| 5 | Data model | 1:00 | `6-erd-simplified.png`; events as the source of truth |
| 6–7 | **Live demo** | 6:00 | The script below |
| 8 | Engineering highlights | 1:30 | Fixture generation, net run rate, offline scoring queue, optimistic locking |
| 9 | Testing | 1:30 | 497 + 81 tests, permission matrix, load test (0.4 s for 200 viewers), accessibility before/after |
| 10 | Deployment | 0:30 | Today: one laptop, phones on its Wi-Fi. Ready for a server: four containers, automatic HTTPS, checked in CI |
| 11 | Process | 0:30 | Six sprints, CI on every push, what each sprint delivered |
| 12 | Limitations and future work | 0:30 | One server, the AI helper, Redis |
| 13 | Thank you / questions | | The repository |

### Demo script (6 minutes)

Before the talk (details in [`DEMO.md`](DEMO.md)):
1. Connect the laptop and the phones to the same hotspot, then run `pnpm demo --reset`.
   **The scorer's phone must not be the hotspot**: step 3.4 puts it in airplane mode.
2. Open these four sessions in separate browser profiles: organizer (laptop), scorer (phone),
   viewer (second phone or a narrow window), and an admin tab.
3. Test the projector and the network.

1. **Visitor (30 s):** the tournament list, then Campus Cup: table, fixtures, stats. Inter-Dept Cup:
   the bracket.
2. **Organizer (1 min):** Valorant Campus Open → **Teams** → approve one team with a note. On the viewer's
   phone, follow Inter-Dept Cup.
3. **Scorer, live (2 min):**
   1. On the phone, **My matches** → an Inter-Dept Cup quarter-final → **Score live** → **Start match**.
   2. On the projector, open the match page as a visitor.
   3. Tap a goal. The score changes on the projector within a second.
   4. Switch the phone to airplane mode, tap another goal (it shows *Offline*), then switch it back: the
      goal arrives.
   5. **Finish match**.
4. **Organizer confirms (30 s):** **Confirm result** on the match page. The bracket moves the winner on. The
   viewer's bell shows the result.
5. **Streaming (1 min, optional):** **Go live** → **This browser** → **Camera**, with the fixture linked:
   the overlay shows the live score.
6. **Admin (1 min):** hide Win A Phone Cup with a reason, then the **Audit log**: the hide, the approval,
   the confirmed result, with before and after.

**Backup:** if the network fails, play a screen recording of the case-study test
(`pnpm exec playwright test -g "case study" --headed`), or run the whole thing on the laptop alone at
`http://localhost:3000`, in separate browser windows.
