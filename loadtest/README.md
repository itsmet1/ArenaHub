# Load test: one live match, many viewers

[`live_match.py`](live_match.py) plays the busiest moment ArenaHub has: a final that hundreds of
people follow on the match page while the scorer logs goals from a phone.

- Every **viewer** loads the match page: the match, its tournament and the fixture list. Then it
  opens the live-updates WebSocket, subscribes to the match, and fetches the match again on every
  push, exactly as the browser does.
- The **scorer** posts a goal every `--interval` seconds.
- For every goal it measures how long until each viewer has fetched the new score. That is the
  delay a real viewer sees. It also measures the response time of every request.

It sets up its own tournament through the API with the demo accounts, so it needs a database with
demo data, and it adds tournaments to it. Never point it at a database you care about.

## Running it

From the repo root, with the backend virtualenv (`httpx` and `websockets` are already installed with
the API):

```bash
# 1. A throwaway database with demo data (PostgreSQL shown; SQLite works too but is not what you deploy)
createdb arenahub_load
cd backend
ARENAHUB_DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/arenahub_load .venv/bin/python -m app.seed

# 2. An API on it, on its own port
ARENAHUB_DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/arenahub_load \
  .venv/bin/python -m uvicorn app.main:app --port 8030 --timeout-keep-alive 30

# 3. In another terminal, from the repo root
backend/.venv/bin/python loadtest/live_match.py --api http://127.0.0.1:8030 --viewers 200 --goals 12 --interval 5
```

| Option | Default | |
|---|---|---|
| `--viewers` | 200 | people on the match page |
| `--goals` | 20 | goals the scorer logs |
| `--interval` | 1.0 | seconds between goals |
| `--ramp` | 5.0 | seconds over which the viewers arrive |
| `--json FILE` | | also write the results as JSON |

It exits non-zero if any request failed or any viewer missed a goal. The scorer's writes stay
inside the live-scoring limit (600 a minute); viewers only read, and reads are not limited.

## Results (Sprint 6)

One Apple M5 laptop ran everything: one API process (uvicorn, no `--workers`), PostgreSQL 17 and the
load generator. A real server keeps the load generator elsewhere, so these numbers are on the safe side.

| Scenario | Goal → every viewer has it | Missed | Errors | Match re-fetch | Scorer's POST |
|---|---|---|---|---|---|
| 200 viewers, a goal every 5 s (a busy real match) | p50 **416 ms** · p95 620 ms · p99 780 ms · max 877 ms | 0 of 2,400 | none | p50 229 ms · p95 490 ms | p50 265 ms |
| 100 viewers, a goal every second | p50 **356 ms** · p95 671 ms · p99 748 ms · max 802 ms | 0 of 2,000 | none | p50 267 ms · p95 559 ms | p50 158 ms |
| 200 viewers, a goal every second (stress) | p50 **753 ms** · p95 2.8 s · p99 4.3 s · max 5.2 s | 0 of 4,000 | none | p50 411 ms · p95 2.3 s | p50 310 ms |

Page loads for 200 viewers arriving over 5 seconds took 5 ms (p50) and 6 ms (p95) per request.

**Reading them.**
- At a real match's pace (even a goal every 5 seconds is far busier than football), 200 viewers all
  see a goal within a second.
- At a goal every second for 200 viewers, one API process is saturated: each re-fetch costs about
  4 ms of CPU (6 queries), so 200 of them a second take most of a core, and updates queue. Nothing
  is lost and nothing fails; they just arrive later.
- To go further, the two cheapest steps are:
  - **Put the new score in the push itself**, so viewers don't re-fetch at all.
  - **Run more API processes.** The live-update hub would then need Redis to reach every process.

**Bugs it found (fixed in this step).** Before the fixes, 200 viewers deadlocked the API. All 40
worker threads waited for a database connection, while every connection sat in a request that had
finished but couldn't get a thread to finish cleaning up. Nothing moved for 30 seconds, then the
requests failed. Two changes fixed it:

- `get_db` closes the session on the event loop instead of on a worker thread.
- `ConcurrencyLimitMiddleware` keeps API requests in flight (32) below both the 40 threads and the
  database pool, which is now sized to 40 connections. Bursts queue instead of deadlocking.

`backend/tests/test_load_guards.py` keeps both in place.

**Running it on a Mac.** macOS queues at most 128 waiting connections, so hundreds of clients
connecting in the same instant are refused. This happens when every viewer joins at once (`--ramp 0`),
or when uvicorn's default 5-second keep-alive matches the goal interval and every connection is
re-opened together. That is why the API above runs with `--timeout-keep-alive 30`. Linux servers
allow 4,096 by default.
