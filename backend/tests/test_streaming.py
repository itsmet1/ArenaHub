import pytest

from app.main import app
from app.services.media import LiveStatus, _status_from_item, get_media

API = "/api/v1"


class FakeMedia:
    def __init__(self):
        self.status = {}
        self.record_cfg = {}
        self.segments = []

    async def path_status(self, path):
        return self.status.get(path, LiveStatus())

    async def all_statuses(self):
        return dict(self.status)

    async def set_recording(self, path, record):
        self.record_cfg[path] = record
        return True

    async def remove_path_config(self, path):
        self.record_cfg.pop(path, None)

    async def recordings(self, path):
        return self.segments

    kick_result = True

    async def kick_publisher(self, path):
        self.kicked = [*getattr(self, "kicked", []), path]
        return self.kick_result


@pytest.fixture
def media():
    fake = FakeMedia()
    app.dependency_overrides[get_media] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_media, None)


def make(client, headers, **kw):
    body = {"title": "Campus Cup Final", "sport": "football", "home_team": "CS Dept", "away_team": "Mech", **kw}
    r = client.post(f"{API}/channels", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def auth(client, **kw):
    return client.post(f"{API}/media/auth", json={"action": "publish", "protocol": "rtmp", **kw})


# ---------- who can create ----------

def test_organizer_and_scorer_can_create_channels(client, users, media):
    for who in ("org", "scorer", "admin"):
        data = make(client, users[who], title=f"Stream by {who}")
        assert data["channel"]["can_manage"] is True
        assert "manage_token" not in data


@pytest.mark.parametrize("who", ["viewer", "cap1"])
def test_viewers_and_captains_cannot_create(client, users, media, who):
    r = client.post(f"{API}/channels", json={"title": "Nope"}, headers=users[who])
    assert r.status_code == 403


def test_anonymous_cannot_create(client, users, media):
    assert client.post(f"{API}/channels", json={"title": "Nope"}).status_code == 401


def test_create_returns_ingest_and_syncs_recording(client, users, media):
    data = make(client, users["org"], record=False)
    slug = data["channel"]["slug"]
    assert slug.startswith("campus-cup-final-")
    assert data["channel"]["owner"]["name"] == "org"
    assert data["ingest"]["rtmp_stream_key"] == f"{slug}?key={data['ingest']['stream_key']}"
    assert data["ingest"]["whip_url"].endswith(f"/live/{slug}/whip")
    assert media.record_cfg[f"live/{slug}"] is False


# ---------- who can manage ----------

def test_owner_manages_others_cannot(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    patch = {"home_score": 2, "clock_label": "63'"}

    for who in ("org2", "scorer", "viewer"):
        assert client.patch(f"{API}/channels/{slug}", json=patch, headers=users[who]).status_code == 403
        assert client.get(f"{API}/channels/{slug}/ingest", headers=users[who]).status_code == 403
        assert client.post(f"{API}/channels/{slug}/rotate-key", headers=users[who]).status_code == 403
        assert client.delete(f"{API}/channels/{slug}", headers=users[who]).status_code == 403
    assert client.patch(f"{API}/channels/{slug}", json=patch).status_code == 401

    r = client.patch(f"{API}/channels/{slug}", json=patch, headers=users["org"])
    assert r.status_code == 200
    assert r.json()["scoreboard"]["home_score"] == 2 and r.json()["scoreboard"]["clock"] == "63'"


def test_admin_can_manage_any_channel(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    assert client.get(f"{API}/channels/{slug}/ingest", headers=users["admin"]).status_code == 200
    assert client.patch(f"{API}/channels/{slug}", json={"away_score": 1}, headers=users["admin"]).status_code == 200


def test_can_manage_flag_and_no_key_leak(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    assert client.get(f"{API}/channels/{slug}", headers=users["org"]).json()["can_manage"] is True
    assert client.get(f"{API}/channels/{slug}", headers=users["org2"]).json()["can_manage"] is False
    public = client.get(f"{API}/channels/{slug}").json()
    assert public["can_manage"] is False
    assert "stream_key" not in str(public) and "ah_" not in str(public)


def test_mine_filter(client, users, media):
    make(client, users["org"], title="Org stream")
    make(client, users["scorer"], title="Scorer stream")
    mine = client.get(f"{API}/channels?mine=true", headers=users["scorer"]).json()["items"]
    assert [c["title"] for c in mine] == ["Scorer stream"]
    assert len(client.get(f"{API}/channels").json()["items"]) == 2
    assert client.get(f"{API}/channels?mine=true").status_code == 401


def test_disabled_owner_loses_access(client, users, media):
    slug = make(client, users["scorer"])["channel"]["slug"]
    me = client.get(f"{API}/auth/me", headers=users["scorer"]).json()
    client.patch(f"{API}/users/{me['id']}/active?active=false", headers=users["admin"])
    assert client.get(f"{API}/channels/{slug}/ingest", headers=users["scorer"]).status_code == 401


# ---------- media server auth hook (stream key) ----------

def test_publish_auth_rtmp_whip_srt(client, users, media):
    data = make(client, users["org"])
    slug, key = data["channel"]["slug"], data["ingest"]["stream_key"]
    path = f"live/{slug}"
    assert auth(client, path=path, query=f"key={key}").status_code == 204  # RTMP
    assert auth(client, path=path, user="publisher", password=key, protocol="webrtc").status_code == 204  # WHIP
    assert auth(client, path=path, token=key, protocol="webrtc").status_code == 204  # Bearer
    assert auth(client, path=path, query="key=nope").status_code == 401
    assert auth(client, path=path).status_code == 401
    assert auth(client, path="live/unknown-0000", query=f"key={key}").status_code == 401
    assert auth(client, path="other/x", query=f"key={key}").status_code == 401
    assert client.get(f"{API}/channels/{slug}").json()["last_live_at"] is not None


def test_read_is_public_but_api_is_not(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    r = client.post(f"{API}/media/auth", json={"action": "read", "path": f"live/{slug}", "protocol": "webrtc"})
    assert r.status_code == 204
    assert client.post(f"{API}/media/auth", json={"action": "api", "path": f"live/{slug}"}).status_code == 401


def test_rotate_key_invalidates_old(client, users, media):
    data = make(client, users["org"])
    slug, old = data["channel"]["slug"], data["ingest"]["stream_key"]
    new = client.post(f"{API}/channels/{slug}/rotate-key", headers=users["org"]).json()
    assert new["stream_key"] != old
    assert auth(client, path=f"live/{slug}", query=f"key={old}").status_code == 401
    assert auth(client, path=f"live/{slug}", query=f"key={new['stream_key']}").status_code == 204


# ---------- status, replays, delete ----------

def test_live_status_and_list_order(client, users, media):
    a = make(client, users["org"], title="Offline match")["channel"]["slug"]
    b = make(client, users["org"], title="Live match")["channel"]["slug"]
    media.status[f"live/{a}"] = LiveStatus()
    media.status[f"live/{b}"] = LiveStatus(live=True, viewers=42, codecs=["H264", "MPEG-4 Audio"])
    items = client.get(f"{API}/channels").json()["items"]
    assert items[0]["slug"] == b
    st = items[0]["status"]
    assert st["live"] and st["viewers"] == 42
    assert st["video_codec"] == "H264" and st["audio_codec"] == "MPEG-4 Audio"
    assert st["webrtc_audio_ok"] is False  # AAC -> player must use HLS for sound


def test_recordings_urls(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    media.segments = [{"start": "2026-12-11T10:00:00Z", "duration": 120.5}]
    rec = client.get(f"{API}/channels/{slug}/recordings").json()
    assert rec[0]["duration"] == 120.5
    assert "/get?" in rec[0]["url"] and "format=mp4" in rec[0]["url"] and f"live%2F{slug}" in rec[0]["url"]


def test_delete_removes_path_config(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    assert client.delete(f"{API}/channels/{slug}", headers=users["org"]).status_code == 204
    assert f"live/{slug}" not in media.record_cfg
    assert client.get(f"{API}/channels/{slug}").status_code == 404


def test_status_parsing_from_mediamtx_payload():
    st = _status_from_item(
        {
            "name": "live/x",
            "online": True,
            "onlineTime": "2026-12-11T10:00:00Z",
            "readerCount": 3,
            "recording": True,
            "tracks2": [{"codec": "H264"}, {"codec": "Opus"}],
        }
    )
    assert st.live and st.viewers == 3 and st.recording
    assert st.video_codec == "H264" and st.audio_codec == "Opus" and st.webrtc_audio_ok


def test_current_migration_revision_is_accepted():
    from sqlalchemy import create_engine, text

    from app.main import check_database_revision, expected_migration_heads

    test_engine = create_engine("sqlite://")
    try:
        with test_engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE alembic_version "
                "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
            ))
            for revision in expected_migration_heads():
                conn.execute(
                    text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
                    {"revision": revision},
                )

        check_database_revision(test_engine)
    finally:
        test_engine.dispose()


@pytest.mark.parametrize("revision", [None, "outdated_revision"])
def test_startup_rejects_missing_or_outdated_migration_revision(monkeypatch, revision):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import StaticPool

    from app import main as main_mod
    from app.config import Settings

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    if revision is not None:
        with test_engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE alembic_version "
                "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
            ))
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
                {"revision": revision},
            )

    monkeypatch.setattr(main_mod, "engine", test_engine)
    monkeypatch.setattr(
        main_mod,
        "get_settings",
        lambda: Settings(env="development", database_url="sqlite://"),
    )
    try:
        with pytest.raises(RuntimeError, match="Database Alembic revision mismatch"):
            with TestClient(main_mod.app):
                pass
    finally:
        test_engine.dispose()


@pytest.mark.parametrize(
    "status, body, expected",
    [
        (200, '[{"start": "2026-12-12T10:00:00Z", "duration": 5}]', [{"start": "2026-12-12T10:00:00Z", "duration": 5}]),
        (404, "not found", []),
        (400, '{"status":"error","error":"lstat /x/recordings/live/abc: no such file or directory"}', []),
        (400, '{"status":"error","error":"invalid path"}', None),
        (500, "boom", None),
    ],
)
def test_recordings_list_from_playback_server(monkeypatch, status, body, expected):
    import asyncio

    import httpx

    from app.services.media import MediaClient

    transport = httpx.MockTransport(lambda req: httpx.Response(status, text=body))
    client = MediaClient("http://api", "http://playback")
    monkeypatch.setattr(client, "_client", lambda: httpx.AsyncClient(transport=transport))
    assert asyncio.run(client.recordings("live/abc")) == expected


# ---------- encoder addresses follow the address the site was opened at ----------

def test_ingest_uses_the_visitors_host_when_rtmp_is_localhost(client, users, media):
    slug = make(client, users["org"])["channel"]["slug"]
    lan = client.get(f"{API}/channels/{slug}/ingest", headers={**users["org"], "Host": "10.99.57.44:3000"}).json()
    assert lan["rtmp_server"] == "rtmp://10.99.57.44:1935/live"
    assert lan["srt_url"].startswith("srt://10.99.57.44:8890?streamid=publish:")
    assert lan["whip_url"] == f"/media/webrtc/live/{slug}/whip"  # same-origin, unchanged

    local = client.get(f"{API}/channels/{slug}/ingest", headers={**users["org"], "Host": "localhost:3000"}).json()
    assert local["rtmp_server"] == "rtmp://localhost:1935/live"


def test_configured_public_rtmp_host_is_kept(client, users, media, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "public_rtmp_url", "rtmp://stream.example.org:1935/live")
    slug = make(client, users["org"])["channel"]["slug"]
    ingest = client.get(f"{API}/channels/{slug}/ingest", headers={**users["org"], "Host": "10.0.0.5:3000"}).json()
    assert ingest["rtmp_server"] == "rtmp://stream.example.org:1935/live"
