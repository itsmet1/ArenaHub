"""Check a running ArenaHub deployment from the outside, the way a browser and an encoder reach it.

    python3 deploy/smoke_test.py https://arenahub.example.edu
    python3 deploy/smoke_test.py https://localhost --insecure --demo --stream   # CI

Checks the web app (security headers, client-side routes, cached assets), the API through the
proxy, live updates (WebSocket upgrade), that MediaMTX is reachable behind /media, and the body
size limit. With --demo it also signs in as the demo organizer (needs `python -m app.seed`).
With --stream it creates a channel, publishes a 10 s test picture over RTMP with ffmpeg, and reads it
back as HLS through the site, which covers the auth hook between MediaMTX and the API.
Only the Python standard library is needed (plus ffmpeg for --stream). Exit code 1 on any failure.
"""
import argparse
import base64
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

failures: list[str] = []


def check(ok: bool, what: str, detail: str = "") -> bool:
    print(f"{'ok  ' if ok else 'FAIL'}  {what}{f'  ({detail})' if detail and not ok else ''}")
    if not ok:
        failures.append(what)
    return ok


class Site:
    def __init__(self, base: str, insecure: bool):
        self.base = base.rstrip("/")
        self.https = self.base.startswith("https://")
        self.ctx = ssl.create_default_context()
        if insecure:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        # Don't follow redirects: a redirect is an answer worth seeing.
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self.ctx),
            type("NoRedirect", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *a, **k: None})(),
        )

    def request(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers or {})
        try:
            with self.opener.open(req, timeout=20) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def media_get(self, path: str):
        """GET under /media like a browser: MediaMTX's HLS server first redirects to a cookie check.
        The redirect must stay under the same prefix (the proxy rewrites MediaMTX's root-relative one)."""
        headers: dict = {}
        prefix = "/".join(path.split("/")[:3]) + "/"
        for _ in range(3):
            status, h, body = self.request("GET", path, headers=headers)
            if status not in (301, 302, 303, 307, 308):
                return status, h, body
            path = h.get("Location", "")
            if not path.startswith(prefix):
                return f"redirect outside {prefix}: {path}", h, body
            if h.get("Set-Cookie"):
                headers["Cookie"] = h["Set-Cookie"].split(";", 1)[0]
        return "too many redirects", h, body

    def json(self, method: str, path: str, data=None, token: str | None = None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        status, h, body = self.request(method, path, json.dumps(data).encode() if data is not None else None, headers)
        try:
            return status, json.loads(body or b"null")
        except ValueError:
            return status, None

    def websocket_status(self, path: str) -> str:
        """Open a WebSocket handshake by hand and return the status line."""
        u = urlsplit(self.base)
        port = u.port or (443 if self.https else 80)
        sock = socket.create_connection((u.hostname, port), timeout=10)
        if self.https:
            sock = self.ctx.wrap_socket(sock, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall(
            (f"GET {path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: {self.base}\r\n\r\n").encode()
        )
        line = sock.recv(1024).split(b"\r\n", 1)[0].decode(errors="replace")
        sock.close()
        return line


def web_checks(site: Site) -> None:
    status, h, body = site.request("GET", "/")
    check(status == 200 and b'<div id="root">' in body, "home page is the app", f"{status}")
    csp = h.get("Content-Security-Policy", "")
    check("default-src 'self'" in csp and "frame-ancestors 'none'" in csp, "content security policy on pages", csp or "missing")
    check(h.get("X-Frame-Options") == "DENY" and h.get("X-Content-Type-Options") == "nosniff", "security headers on pages")
    if site.https:
        check("max-age=" in h.get("Strict-Transport-Security", ""), "HSTS on pages")
    check("Server" not in h, "no Server header", h.get("Server", ""))
    check(h.get("Cache-Control") == "no-cache", "index.html is always revalidated", h.get("Cache-Control", "missing"))

    asset = re.search(rb'src="(/assets/[^"]+\.js)"', body)
    if check(bool(asset), "page links its script bundle"):
        status, h, _ = site.request("GET", asset.group(1).decode())
        check(status == 200 and "immutable" in h.get("Cache-Control", ""), "hashed assets are cached for good", f"{status} {h.get('Cache-Control')}")

    status, _, body = site.request("GET", "/tournaments/1?tab=fixtures")
    check(status == 200 and b'<div id="root">' in body, "client-side routes fall back to the app", f"{status}")

    u = urlsplit(site.base)
    if site.https and not u.port:  # plain http is on port 80 only for a real (default-port) site
        try:
            status, h, _ = Site(f"http://{u.hostname}", True).request("GET", "/tournaments")
            check(status in (301, 308) and h.get("Location", "").startswith("https://"), "http redirects to https", f"{status}")
        except OSError as e:
            check(False, "http redirects to https", str(e))


def api_checks(site: Site) -> None:
    status, body = site.json("GET", "/api/v1/health")
    check(status == 200 and body and body.get("status") == "ok", "API answers through the proxy", f"{status} {body}")
    check(bool(body) and body.get("media_server") == "ok", "API reaches the media server", f"{body}")
    if body and body.get("version"):
        print(f"      API version {body['version']}")
    status, h, _ = site.request("GET", "/api/v1/tournaments")
    check(status == 200, "public tournament list", f"{status}")
    check(h.get("X-Content-Type-Options") == "nosniff" and "Content-Security-Policy" in h, "API security headers")
    check(site.websocket_status("/api/v1/ws").startswith("HTTP/1.1 101"), "live updates (WebSocket upgrade)")

    big = b'{"email":"' + b"a" * 3_000_000 + b'"}'
    try:
        status, _, _ = site.request("POST", "/api/v1/auth/login", big, {"Content-Type": "application/json"})
    except urllib.error.URLError as e:  # the proxy may hang up before the upload ends: also a refusal
        status = 413 if isinstance(e.reason, (BrokenPipeError, ConnectionResetError)) else str(e)
    check(status == 413, "oversized request bodies are refused", f"{status}")

    # MediaMTX behind /media: an unknown stream is refused by MediaMTX itself (401/404), not by
    # the proxy (502/503/504 would mean it can't reach the media server).
    for path in ("/media/hls/live/no-such-stream/index.m3u8", "/media/playback/list?path=live/no-such-stream"):
        status, _, _ = site.media_get(path)
        check(status in (400, 401, 404), f"media server reachable at {path.split('/')[2]}", f"{status}")
    status, _, _ = site.request("POST", "/media/webrtc/live/no-such-stream/whep", b"v=0", {"Content-Type": "application/sdp"})
    check(status in (400, 401, 404), "media server reachable at webrtc", f"{status}")


def sign_in(site: Site) -> str | None:
    status, body = site.json("POST", "/api/v1/auth/login", {"email": "organizer@arenahub.dev", "password": "arena123"})
    check(status == 200 and bool(body and body.get("access_token")), "demo organizer signs in", f"{status}")
    return (body or {}).get("access_token")


def stream_check(site: Site, token: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not check(bool(ffmpeg), "ffmpeg is installed (for --stream)"):
        return
    status, created = site.json("POST", "/api/v1/channels", {"title": "Smoke test", "record": False}, token)
    if not check(status == 201, "organizer creates a channel", f"{status} {created}"):
        return
    channel, ingest = created["channel"], created["ingest"]
    target = f"{ingest['rtmp_server']}/{ingest['rtmp_stream_key']}"
    pub = subprocess.Popen(
        [ffmpeg, "-loglevel", "error", "-re", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25", "-t", "20",
         "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-g", "25", "-f", "flv", target],
    )
    try:
        live = False
        for _ in range(20):
            time.sleep(1)
            status, ch = site.json("GET", f"/api/v1/channels/{channel['slug']}", token=token)
            live = bool(status == 200 and ch["status"]["live"])
            if live:
                break
        check(live, "RTMP publish with the stream key goes live", f"{pub.poll()=}")
        playlist = b""
        for _ in range(15):
            status, _, playlist = site.media_get(channel["playback"]["hls"])
            if status == 200 and b"#EXTM3U" in playlist:
                break
            time.sleep(1)
        check(b"#EXTM3U" in playlist, "viewers get the stream as HLS through the site", f"{status}")
        bad = f"{ingest['rtmp_server']}/{channel['slug']}?key=wrong"
        refused = subprocess.run(
            [ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc", "-t", "2", "-c:v", "libx264", "-f", "flv", bad],
            capture_output=True, timeout=30,
        )
        check(refused.returncode != 0, "a wrong stream key is refused")
    finally:
        pub.kill()
        pub.wait()
        site.json("POST", f"/api/v1/channels/{channel['slug']}/stop", {}, token)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("url", help="the site's address, e.g. https://arenahub.example.edu")
    p.add_argument("--insecure", action="store_true", help="accept a certificate that isn't trusted (Caddy's local CA)")
    p.add_argument("--demo", action="store_true", help="also sign in as the demo organizer")
    p.add_argument("--stream", action="store_true", help="also publish and play a test stream (implies --demo)")
    a = p.parse_args()
    site = Site(a.url, a.insecure)
    web_checks(site)
    api_checks(site)
    if a.demo or a.stream:
        token = sign_in(site)
        if a.stream and token:
            stream_check(site, token)
    print(f"\n{len(failures)} failed" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
