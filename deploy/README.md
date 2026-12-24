# Deploying ArenaHub

ArenaHub runs on one Linux server as four containers, started with Docker Compose:

| Container | What it does | Reachable from outside |
|---|---|---|
| `web` | Caddy: serves the built app, gets the HTTPS certificate, forwards `/api` and `/media` | 80, 443 (TCP and UDP) |
| `api` | FastAPI on uvicorn; migrates the database when it starts | no |
| `db` | PostgreSQL 17 | no |
| `mediamtx` | MediaMTX 1.22: takes streams in, plays them out, keeps replays | 1935 (RTMP), 8890/udp (SRT), 8189 TCP and UDP (WebRTC media) |

```
browser / phone ──HTTPS 443──▶ web (Caddy) ──/api──▶ api ──▶ db
                                    └──────/media──▶ mediamtx ◀── encoders (RTMP 1935, SRT 8890)
browser ◀──────────── WebRTC media 8189 ──────────────┘   └── auth hook ──▶ api
```

The files: [`docker-compose.prod.yml`](../docker-compose.prod.yml), [`Dockerfile`](../Dockerfile) (web),
[`backend/Dockerfile`](../backend/Dockerfile) (api), [`Caddyfile`](Caddyfile),
[`mediamtx.docker.yml`](mediamtx.docker.yml), [`production.env.example`](production.env.example).
Every push builds this stack in CI and checks it with [`smoke_test.py`](smoke_test.py).

Already running nginx? [`nginx.conf.example`](nginx.conf.example) and
[`mediamtx.production.yml`](mediamtx.production.yml) set up the same thing without containers.

## What you need

- A Linux server with a public IP address: 2 CPU cores, 2 GB of memory and 20 GB of disk are enough for a
  campus tournament (one API process keeps about 200 viewers of a live match within a second of each goal,
  see [`loadtest/README.md`](../loadtest/README.md)). Video goes through the server, so pick one with
  generous bandwidth: each viewer of a 720p stream takes about 2–3 Mbit/s.
- [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/).
- A domain name, with an `A` record pointing at the server's IP (for example `arenahub.example.edu`).
- These ports open in the server's firewall (and in the cloud provider's, if it has one):

  | Port | For |
  |---|---|
  | 80/tcp, 443/tcp, 443/udp | the site (80 is needed for the certificate and redirects to https) |
  | 1935/tcp | RTMP from OBS and phone apps |
  | 8890/udp | SRT |
  | 8189/udp, 8189/tcp | WebRTC video (the browser studio and low-latency viewing) |

## First start

```bash
git clone https://github.com/itsmet1/ArenaHub.git && cd ArenaHub
cp deploy/production.env.example .env
nano .env                     # DOMAIN, PUBLIC_IP, and two secrets made with `openssl rand -hex 32`
docker compose -f docker-compose.prod.yml up -d --build
```

The first build takes a few minutes. Then check everything from outside:

```bash
python3 deploy/smoke_test.py https://arenahub.example.edu
```

It checks the pages and their security headers, the API, live updates, the media server and the upload
limit, and ends with `all checks passed`.

The API refuses to start with unsafe settings: a missing or short `SECRET_KEY`, or an address that isn't
https. If `docker compose ps` shows it restarting, `docker compose -f docker-compose.prod.yml logs api`
says why.

## Accounts

**Demo data**, for a presentation. This **deletes everything** in the database and loads the demo
tournaments and accounts. Every demo account has the password `arena123`, so don't use it on a real site:

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.seed
python3 deploy/smoke_test.py https://arenahub.example.edu --demo --stream   # also signs in, and streams
```

(`--stream` needs `ffmpeg` on the machine running the test.)

**A real site** starts empty. Sign up on the site, then make that account the first admin:

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.make_admin you@example.edu
```

That admin hands out the Organizer and Scorer roles from the admin pages (`/admin/users`).

**Password reset emails** need an SMTP server: fill in the `SMTP_*` lines in `.env` and run
`docker compose -f docker-compose.prod.yml up -d` again. Without one, reset links only go to the API log.

## Streaming from outside

- OBS and phone apps send RTMP to `rtmp://<domain>:1935/live`. Each channel's Studio page shows the
  exact server and stream key.
- The browser studio and low-latency viewing use WebRTC. Its video goes straight to the server on port
  8189, not through Caddy, so `PUBLIC_IP` in `.env` must be the server's public address.
- Some mobile networks and strict firewalls block direct WebRTC. Viewers on those networks fall back to
  HLS, which is a few seconds behind. Broadcasting from the browser on those networks needs a TURN server,
  such as [coturn](https://github.com/coturn/coturn). To use one, put it in `webrtcICEServers2` in
  [`mediamtx.docker.yml`](mediamtx.docker.yml) (the format is shown in
  [`mediamtx.production.yml`](mediamtx.production.yml)) and restart `mediamtx`.
- Replays are kept for 7 days in the `recordings` volume (`recordDeleteAfter` in
  [`mediamtx.docker.yml`](mediamtx.docker.yml)).

## Upkeep

All commands are run from the repository folder. Shorten them with `export COMPOSE_FILE=docker-compose.prod.yml`.

| Task | Command |
|---|---|
| Update to the latest code | `git pull && docker compose up -d --build` (migrations run when the API starts) |
| See what's running | `docker compose ps` |
| Follow the logs | `docker compose logs -f api` (or `web`, `mediamtx`, `db`) |
| Back up the database | `docker compose exec -T db pg_dump -U arenahub arenahub \| gzip > arenahub-$(date +%F).sql.gz` |
| Restore a backup | `docker compose stop api`, then `docker compose exec db dropdb -U arenahub arenahub && docker compose exec db createdb -U arenahub arenahub`, then `gunzip -c arenahub-2027-01-15.sql.gz \| docker compose exec -T db psql -q -U arenahub -d arenahub`, then `docker compose start api` |
| Stop everything | `docker compose down` (the data stays in the volumes) |

Keep the volumes. `db-data` holds the database, `recordings` the replays, and `caddy-data` the
certificates. If `caddy-data` is lost, Caddy asks for new certificates, and Let's Encrypt limits how
often it can.
`docker compose down -v` deletes all of them.

## Limits of this setup

- **One API process.** Live updates go through a hub inside the process, so the API runs one uvicorn
  worker. More API servers would need the hub to fan out through something like Redis
  (`backend/app/realtime.py`).
- **One server.** The database, video and app share it. For a bigger event, move PostgreSQL to a
  managed database by changing `ARENAHUB_DATABASE_URL`, and MediaMTX to its own machine.
