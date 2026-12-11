import os

os.environ["ARENAHUB_DATABASE_URL"] = "sqlite://"  # in-memory, set before app import

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main as main_mod
from app.db import Base, get_db
from app.media import LiveStatus, _status_from_item, get_media
from app.main import create_app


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


@pytest.fixture
def ctx(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    media = FakeMedia()

    async def no_loop():
        return None

    monkeypatch.setattr(main_mod, "resync_loop", no_loop)
    app = create_app()

    def db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_media] = lambda: media
    with TestClient(app) as client:
        yield client, media


def make(client, **kw):
    body = {"title": "Campus Cup Final", "sport": "football", "home_team": "CS Dept", "away_team": "Mech", **kw}
    r = client.post("/api/v1/channels", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def auth(client, **kw):
    return client.post("/api/v1/media/auth", json={"action": "publish", "protocol": "rtmp", **kw})


def test_create_returns_secrets_and_syncs_recording(ctx):
    client, media = ctx
    data = make(client, record=False)
    slug = data["channel"]["slug"]
    assert slug.startswith("campus-cup-final-")
    assert data["manage_token"].startswith("mt_")
    assert data["ingest"]["rtmp_stream_key"] == f"{slug}?key={data['ingest']['stream_key']}"
    assert data["ingest"]["whip_url"].endswith(f"/live/{slug}/whip")
    assert media.record_cfg[f"live/{slug}"] is False
    # Public read never leaks the key
    pub = client.get(f"/api/v1/channels/{slug}").json()
    assert "stream_key" not in str(pub)


def test_manage_token_required(ctx):
    client, _ = ctx
    data = make(client)
    slug = data["channel"]["slug"]
    assert client.patch(f"/api/v1/channels/{slug}", json={"home_score": 1}).status_code == 403
    assert client.get(f"/api/v1/channels/{slug}/ingest", headers={"X-Manage-Token": "mt_wrong"}).status_code == 403
    h = {"X-Manage-Token": data["manage_token"]}
    r = client.patch(f"/api/v1/channels/{slug}", json={"home_score": 2, "clock_label": "63'"}, headers=h)
    assert r.status_code == 200
    assert r.json()["scoreboard"]["home_score"] == 2
    assert r.json()["scoreboard"]["clock"] == "63'"


def test_publish_auth_rtmp_whip_srt(ctx):
    client, _ = ctx
    data = make(client)
    slug, key = data["channel"]["slug"], data["ingest"]["stream_key"]
    path = f"live/{slug}"
    assert auth(client, path=path, query=f"key={key}").status_code == 204  # RTMP
    assert auth(client, path=path, user="publisher", password=key, protocol="webrtc").status_code == 204  # WHIP
    assert auth(client, path=path, token=key, protocol="webrtc").status_code == 204  # Bearer
    assert auth(client, path=path, query="key=nope").status_code == 401
    assert auth(client, path=path).status_code == 401
    assert auth(client, path="live/unknown-0000", query=f"key={key}").status_code == 401
    assert auth(client, path="other/x", query=f"key={key}").status_code == 401
    assert client.get(f"/api/v1/channels/{slug}").json()["last_live_at"] is not None


def test_read_is_public_but_api_is_not(ctx):
    client, _ = ctx
    slug = make(client)["channel"]["slug"]
    r = client.post("/api/v1/media/auth", json={"action": "read", "path": f"live/{slug}", "protocol": "webrtc"})
    assert r.status_code == 204
    r = client.post("/api/v1/media/auth", json={"action": "api", "path": f"live/{slug}"})
    assert r.status_code == 401


def test_rotate_key_invalidates_old(ctx):
    client, _ = ctx
    data = make(client)
    slug, old = data["channel"]["slug"], data["ingest"]["stream_key"]
    new = client.post(f"/api/v1/channels/{slug}/rotate-key", headers={"X-Manage-Token": data["manage_token"]}).json()
    assert new["stream_key"] != old
    assert auth(client, path=f"live/{slug}", query=f"key={old}").status_code == 401
    assert auth(client, path=f"live/{slug}", query=f"key={new['stream_key']}").status_code == 204


def test_live_status_and_list_order(ctx):
    client, media = ctx
    a = make(client, title="Offline match")["channel"]["slug"]
    b = make(client, title="Live match")["channel"]["slug"]
    media.status[f"live/{a}"] = LiveStatus()
    media.status[f"live/{b}"] = LiveStatus(live=True, viewers=42, codecs=["H264", "MPEG-4 Audio"])
    items = client.get("/api/v1/channels").json()["items"]
    assert items[0]["slug"] == b
    st = items[0]["status"]
    assert st["live"] and st["viewers"] == 42
    assert st["video_codec"] == "H264" and st["audio_codec"] == "MPEG-4 Audio"
    assert st["webrtc_audio_ok"] is False  # AAC -> player must use HLS for sound


def test_recordings_urls(ctx):
    client, media = ctx
    slug = make(client)["channel"]["slug"]
    media.segments = [{"start": "2026-12-11T10:00:00Z", "duration": 120.5}]
    rec = client.get(f"/api/v1/channels/{slug}/recordings").json()
    assert rec[0]["duration"] == 120.5
    assert "/get?" in rec[0]["url"] and "format=mp4" in rec[0]["url"] and f"live%2F{slug}" in rec[0]["url"]


def test_delete_removes_path_config(ctx):
    client, media = ctx
    data = make(client)
    slug = data["channel"]["slug"]
    assert client.delete(f"/api/v1/channels/{slug}", headers={"X-Manage-Token": data["manage_token"]}).status_code == 204
    assert f"live/{slug}" not in media.record_cfg
    assert client.get(f"/api/v1/channels/{slug}").status_code == 404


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
