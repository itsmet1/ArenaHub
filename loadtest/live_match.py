"""Load test: many people watch one live match while the scorer logs goals.

Every viewer does what the match page does: load the page (match, tournament, fixtures), open a
WebSocket, subscribe to the match, and re-fetch it on every push. The scorer posts a goal every
--interval seconds. For every goal we measure how long until each viewer has fetched the new score
(goal sent -> viewer sees it), plus the response times of every request.

Run it against a throwaway API with demo data (see loadtest/README.md):
    backend/.venv/bin/python loadtest/live_match.py --api http://127.0.0.1:8030 --viewers 200
It sets up its own tournament with the demo accounts (password arena123), so never point it at a
database you care about.
"""
import argparse
import asyncio
import json
import sys
import time
from collections import defaultdict

import httpx
import websockets

PASSWORD = "arena123"


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    values = sorted(values)
    k = (len(values) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


class Stats:
    def __init__(self):
        self.times: dict[str, list[float]] = defaultdict(list)  # request name -> seconds
        self.errors: dict[str, int] = defaultdict(int)

    async def request(self, client: httpx.AsyncClient, name: str, method: str, url: str, **kw) -> httpx.Response | None:
        start = time.perf_counter()
        try:
            r = await client.request(method, url, **kw)
        except httpx.HTTPError as e:
            self.errors[f"{name}: {type(e).__name__}"] += 1
            return None
        self.times[name].append(time.perf_counter() - start)
        if r.status_code >= 400:
            self.errors[f"{name}: HTTP {r.status_code}"] += 1
        return r


async def sign_in(client: httpx.AsyncClient, email: str) -> dict:
    r = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def set_up(client: httpx.AsyncClient) -> tuple[int, int, int, dict]:
    """A two-team knockout, live, scored by the demo referee. Returns (tournament, match, home team, scorer headers)."""
    org = await sign_in(client, "organizer@arenahub.dev")
    scorer = await sign_in(client, "scorer@arenahub.dev")

    async def ok(r: httpx.Response, code: int = 200) -> dict:
        if r.status_code != code:
            sys.exit(f"setup failed: {r.request.method} {r.request.url} -> {r.status_code} {r.text}")
        return r.json() if r.content else {}

    stamp = time.strftime("%H:%M:%S")
    t = await ok(await client.post("/tournaments", headers=org, json={
        "name": f"Load test {stamp}", "sport": "football", "format": "knockout",
        "max_teams": 2, "min_squad": 1, "max_squad": 5}), 201)
    await ok(await client.patch(f"/tournaments/{t['id']}/status", headers=org, json={"status": "registration_open"}))
    for dept in ("mech", "eee"):
        cap = await sign_in(client, f"{dept}@arenahub.dev")
        team = await ok(await client.post(f"/tournaments/{t['id']}/teams", headers=cap, json={
            "name": f"Load {dept.upper()} {stamp}", "players": [{"name": "Striker", "jersey_number": 9}]}), 201)
        await ok(await client.post(f"/teams/{team['id']}/review", headers=org, json={"decision": "approved"}))
    await ok(await client.patch(f"/tournaments/{t['id']}/status", headers=org, json={"status": "registration_closed"}))
    match = (await ok(await client.post(f"/tournaments/{t['id']}/fixtures", headers=org, json={}), 201))[0]
    me = await ok(await client.get("/auth/me", headers=scorer))
    await ok(await client.patch(f"/matches/{match['id']}", headers=org, json={"scorer_id": me["id"]}))
    await ok(await client.post(f"/matches/{match['id']}/start", headers=scorer))
    return t["id"], match["id"], match["home_team"]["id"], scorer


async def viewer(n: int, ws_url: str, client: httpx.AsyncClient, stats: Stats, tid: int, mid: int,
                 seen: dict[int, dict[int, float]], ready: asyncio.Event, ready_count: list[int], total: int,
                 done: asyncio.Event, ws_errors: list[str], delay: float) -> None:
    await asyncio.sleep(delay)  # people arrive over the ramp-up, not in the same millisecond
    # The page load: the match, its tournament and the fixture list.
    await asyncio.gather(
        stats.request(client, "page: GET /matches/{id}", "GET", f"/matches/{mid}"),
        stats.request(client, "page: GET /tournaments/{id}", "GET", f"/tournaments/{tid}"),
        stats.request(client, "page: GET /tournaments/{id}/matches", "GET", f"/tournaments/{tid}/matches"),
    )
    best = 0
    try:
        async with websockets.connect(ws_url, open_timeout=30, max_queue=None) as ws:
            await ws.send(json.dumps({"action": "subscribe", "topic": f"match:{mid}"}))
            while json.loads(await ws.recv()).get("type") != "subscribed":
                pass
            ready_count[0] += 1
            if ready_count[0] == total:
                ready.set()
            while not done.is_set():
                try:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=0.5))
                except asyncio.TimeoutError:
                    continue
                if msg.get("topic") != f"match:{mid}":
                    continue
                r = await stats.request(client, "push: GET /matches/{id}", "GET", f"/matches/{mid}")
                if r is not None and r.status_code == 200:
                    now = time.perf_counter()
                    score = r.json()["home_score"] or 0
                    for goal in range(best + 1, score + 1):  # a fetch may bring several goals at once
                        seen[goal][n] = now
                    best = max(best, score)
    except Exception as e:  # connection refused, closed early, ...
        ws_errors.append(f"viewer {n}: {type(e).__name__}: {e}")
        ready_count[0] += 1
        if ready_count[0] == total:
            ready.set()


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8030", help="API origin (no /api/v1)")
    ap.add_argument("--viewers", type=int, default=200)
    ap.add_argument("--goals", type=int, default=20)
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between goals")
    ap.add_argument("--ramp", type=float, default=5.0, help="seconds over which the viewers arrive")
    ap.add_argument("--json", help="also write the results to this file")
    args = ap.parse_args()

    base = args.api.rstrip("/") + "/api/v1"
    ws_url = base.replace("http", "ws", 1) + "/ws"
    stats = Stats()
    limits = httpx.Limits(max_connections=args.viewers + 10, max_keepalive_connections=args.viewers + 10)
    async with httpx.AsyncClient(base_url=base, timeout=30, limits=limits) as client:
        tid, mid, home, scorer = await set_up(client)
        print(f"tournament {tid}, match {mid} is live; {args.viewers} viewers joining…", flush=True)

        seen: dict[int, dict[int, float]] = defaultdict(dict)  # goal -> viewer -> when they saw it
        ready, done = asyncio.Event(), asyncio.Event()
        ready_count, ws_errors = [0], []
        joined = time.perf_counter()
        tasks = [asyncio.create_task(viewer(i, ws_url, client, stats, tid, mid, seen, ready, ready_count,
                                            args.viewers, done, ws_errors, args.ramp * i / args.viewers))
                 for i in range(args.viewers)]
        await asyncio.wait_for(ready.wait(), timeout=120 + args.ramp)
        connected = args.viewers - len(ws_errors)
        print(f"{connected} viewers subscribed in {time.perf_counter() - joined:.1f}s; scoring {args.goals} goals…",
              flush=True)

        sent: dict[int, float] = {}
        for goal in range(1, args.goals + 1):
            sent[goal] = time.perf_counter()
            await stats.request(client, "scorer: POST /matches/{id}/events", "POST", f"/matches/{mid}/events",
                                headers=scorer, json={"kind": "goal", "team_id": home})
            await asyncio.sleep(args.interval)
        await asyncio.sleep(3)  # let the last pushes land
        done.set()
        await asyncio.gather(*tasks)

    latencies = [seen[g][v] - sent[g] for g in sent for v in seen[g]]
    missed = sum(connected - len(seen[g]) for g in sent)
    result = {
        "viewers": args.viewers, "connected": connected, "goals": args.goals,
        "goal_to_viewer_ms": {p: round(pct(latencies, p) * 1000) for p in (50, 95, 99)} | {
            "max": round(max(latencies, default=float("nan")) * 1000)},
        "goal_updates_missed": missed,
        "requests": {name: {"count": len(v), "p50_ms": round(pct(v, 50) * 1000), "p95_ms": round(pct(v, 95) * 1000),
                            "p99_ms": round(pct(v, 99) * 1000)} for name, v in stats.times.items()},
        "errors": dict(stats.errors) | ({"websocket": len(ws_errors)} if ws_errors else {}),
    }

    print(f"\nGoal sent → viewer has the new score ({len(latencies)} deliveries to {connected} viewers):")
    g = result["goal_to_viewer_ms"]
    print(f"  p50 {g[50]} ms · p95 {g[95]} ms · p99 {g[99]} ms · max {g['max']} ms · missed {missed}")
    print("\nRequests:")
    width = max(map(len, result["requests"]))
    for name, r in result["requests"].items():
        print(f"  {name:<{width}}  {r['count']:>6}  p50 {r['p50_ms']:>4} ms  p95 {r['p95_ms']:>4} ms  p99 {r['p99_ms']:>4} ms")
    print("\nErrors:", ", ".join(f"{k} × {v}" for k, v in result["errors"].items()) or "none")
    for line in ws_errors[:5]:
        print("  ", line)
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=2)
    if result["errors"] or missed:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
