# ArenaHub: database and architecture

Design documentation for ArenaHub, a sports and esports tournament platform with live streaming
(CSE 3422 Software Engineering Laboratory, United International University).

Everything here describes the system **as built**. The diagrams and tables were produced from the source
code and the real PostgreSQL schema, not drawn separately.

| # | Document | Contents |
|---|---|---|
| 1 | [System architecture](1-system-architecture.md) | system diagram, technology stack, request flows (sequence diagrams, including a live goal), deployment, security |
| 2 | [ERD](2-erd.md) | entity relationship diagram of all 12 tables, plus a simplified version |
| 3 | [Database schema and relationships](3-database-schema.md) | every table and column, keys, the 21 relationships with cardinality and delete rules, enumerations, state diagrams (tournament, match, team review), indexes, normalisation, migration history |
| 4 | [Modular repository structure](4-repository-structure.md) | folder layout, backend layers, frontend feature modules, dependency rules |
| — | [schema.sql](schema.sql) | exact PostgreSQL DDL, generated from the migrations |
| — | [diagrams/](diagrams/) | every diagram as SVG and PNG (for slides and reports) |

## At a glance

- **Architecture:** three tiers (React browser app → FastAPI API → PostgreSQL) plus a MediaMTX media
  server for live video. One HTTPS origin; live updates over WebSockets.
- **Database:** 12 tables: `users`, `tournaments`, `teams`, `players`, `matches`, `match_events`,
  `notifications`, `tournament_follows`, `audit_log`, `channels`, `refresh_tokens`, `password_reset_tokens`.
  Third normal form; schema versioned with 11 Alembic migrations.
- **Repository:** one repository with separate frontend (`src/`), backend (`backend/`), media
  configuration (`media/`), tests (`backend/tests/`, `e2e/`) and documentation (`docs/`).

## Diagram images

| Diagram | SVG | PNG |
|---|---|---|
| System diagram | [svg](diagrams/1-system-diagram.svg) | [png](diagrams/1-system-diagram.png) |
| Sequence: entering a result | [svg](diagrams/2-sequence-enter-result.svg) | [png](diagrams/2-sequence-enter-result.png) |
| Sequence: going live | [svg](diagrams/3-sequence-go-live.svg) | [png](diagrams/3-sequence-go-live.png) |
| Deployment | [svg](diagrams/4-deployment.svg) | [png](diagrams/4-deployment.png) |
| ERD (full) | [svg](diagrams/5-erd-full.svg) | [png](diagrams/5-erd-full.png) |
| ERD (simplified) | [svg](diagrams/6-erd-simplified.svg) | [png](diagrams/6-erd-simplified.png) |
| Tournament lifecycle | [svg](diagrams/7-state-tournament.svg) | [png](diagrams/7-state-tournament.png) |
| Team registration review | [svg](diagrams/8-state-team-review.svg) | [png](diagrams/8-state-team-review.png) |
| Backend layers | [svg](diagrams/9-backend-layers.svg) | [png](diagrams/9-backend-layers.png) |
| Frontend modules | [svg](diagrams/10-frontend-modules.svg) | [png](diagrams/10-frontend-modules.png) |
| Sequence: a live goal | [svg](diagrams/11-sequence-live-goal.svg) | [png](diagrams/11-sequence-live-goal.png) |
| Match lifecycle | [svg](diagrams/12-state-match.svg) | [png](diagrams/12-state-match.png) |

The diagrams are written in Mermaid inside the documents, so GitHub shows them directly. To regenerate
the images after editing a diagram: `npx @mermaid-js/mermaid-cli -i diagram.mmd -o diagram.svg`, or paste
the diagram into https://mermaid.live.
