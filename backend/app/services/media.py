"""Thin client for the MediaMTX control API and playback server.

MediaMTX does the heavy lifting (ingest, WebRTC, LL-HLS, recording). The API only
asks it questions (is this path live? how many readers?) and pushes per-path config.
Every call degrades gracefully: if the media server is down we report "offline".
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import quote

import httpx

from ..config import get_settings

log = logging.getLogger("arenahub.media")

VIDEO_CODECS = {"AV1", "VP9", "VP8", "H265", "H264", "MPEG-4 Video", "MPEG-1/2 Video", "M-JPEG"}
# Audio codecs a browser can decode over WebRTC. AAC (what RTMP/OBS sends) is not one of them.
WEBRTC_AUDIO = {"Opus", "G711", "G722"}


@dataclass
class LiveStatus:
    reachable: bool = True
    live: bool = False
    since: Optional[str] = None
    viewers: int = 0
    recording: bool = False
    codecs: List[str] = field(default_factory=list)

    @property
    def video_codec(self) -> Optional[str]:
        return next((c for c in self.codecs if c in VIDEO_CODECS), None)

    @property
    def audio_codec(self) -> Optional[str]:
        return next((c for c in self.codecs if c not in VIDEO_CODECS), None)

    @property
    def webrtc_audio_ok(self) -> bool:
        audio = self.audio_codec
        return audio is None or audio in WEBRTC_AUDIO


def _status_from_item(item: dict) -> LiveStatus:
    online = bool(item.get("online", item.get("ready", False)))
    codecs = [t.get("codec", "") for t in item.get("tracks2") or []]
    if not codecs:  # older MediaMTX
        codecs = list(item.get("tracks") or [])
    return LiveStatus(
        live=online,
        since=item.get("onlineTime") or item.get("readyTime"),
        viewers=int(item.get("readerCount", len(item.get("readers") or []))),
        recording=bool(item.get("recording", False)),
        codecs=codecs,
    )


class MediaClient:
    def __init__(self, api_url: str, playback_url: str, timeout: float = 2.0):
        self.api_url = api_url.rstrip("/")
        self.playback_url = playback_url.rstrip("/")
        self.timeout = timeout

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout)

    async def path_status(self, path: str) -> LiveStatus:
        try:
            async with self._client() as c:
                r = await c.get(f"{self.api_url}/v3/paths/get/{quote(path, safe='/')}")
        except httpx.HTTPError:
            return LiveStatus(reachable=False)
        if r.status_code == 404:
            return LiveStatus()
        if r.status_code != 200:
            log.warning("mediamtx paths/get %s -> %s", path, r.status_code)
            return LiveStatus(reachable=False)
        return _status_from_item(r.json())

    async def all_statuses(self) -> Optional[Dict[str, LiveStatus]]:
        """Status of every active path, keyed by path name. None if unreachable."""
        try:
            async with self._client() as c:
                r = await c.get(f"{self.api_url}/v3/paths/list", params={"itemsPerPage": 1000})
            r.raise_for_status()
        except httpx.HTTPError:
            return None
        return {i["name"]: _status_from_item(i) for i in r.json().get("items", [])}

    async def set_recording(self, path: str, record: bool) -> bool:
        """Create or update the per-path config that switches recording on/off."""
        name = quote(path, safe="/")
        body = {"record": record}
        try:
            async with self._client() as c:
                cur = await c.get(f"{self.api_url}/v3/config/paths/get/{name}")
                if cur.status_code == 200:
                    if cur.json().get("record") == record:
                        return True
                    r = await c.post(f"{self.api_url}/v3/config/paths/patch/{name}", json=body)
                else:
                    r = await c.post(f"{self.api_url}/v3/config/paths/add/{name}", json=body)
            if r.status_code >= 300:
                log.warning("mediamtx config %s -> %s %s", path, r.status_code, r.text)
                return False
            return True
        except httpx.HTTPError:
            return False

    async def path_record_configs(self) -> Optional[Dict[str, bool]]:
        """{path name: record flag} for every named path config. None if unreachable."""
        try:
            async with self._client() as c:
                r = await c.get(f"{self.api_url}/v3/config/paths/list", params={"itemsPerPage": 10000})
            r.raise_for_status()
        except httpx.HTTPError:
            return None
        return {i["name"]: bool(i.get("record")) for i in r.json().get("items", [])}

    async def remove_path_config(self, path: str) -> None:
        try:
            async with self._client() as c:
                await c.post(f"{self.api_url}/v3/config/paths/delete/{quote(path, safe='/')}")
        except httpx.HTTPError:
            pass

    # MediaMTX names each kind of publisher connection differently in its control API.
    KICK_ENDPOINTS = {
        "rtmpConn": "rtmpconns", "rtmpsConn": "rtmpsconns", "srtConn": "srtconns",
        "webRTCSession": "webrtcsessions", "rtspSession": "rtspsessions", "rtspsSession": "rtspssessions",
    }

    async def kick_publisher(self, path: str) -> Optional[bool]:
        """Disconnect whoever is publishing `path`. True: kicked; False: nobody was publishing;
        None: the media server couldn't be reached (the stop still holds through the auth hook)."""
        try:
            async with self._client() as c:
                r = await c.get(f"{self.api_url}/v3/paths/get/{quote(path, safe='/')}")
                if r.status_code == 404:
                    return False
                if r.status_code != 200:
                    log.warning("mediamtx paths/get %s -> %s", path, r.status_code)
                    return None
                source = r.json().get("source") or {}
                kind = self.KICK_ENDPOINTS.get(source.get("type", ""))
                if kind is None or not source.get("id"):
                    return False
                k = await c.post(f"{self.api_url}/v3/{kind}/kick/{quote(source['id'], safe='')}")
        except httpx.HTTPError:
            return None
        if k.status_code == 404:  # it disconnected on its own meanwhile
            return False
        if k.status_code != 200:
            log.warning("mediamtx kick %s -> %s", path, k.status_code)
            return None
        return True

    async def recordings(self, path: str) -> Optional[List[dict]]:
        """Recorded segments for a path: [{start, duration}], newest first. None if unreachable."""
        try:
            async with self._client() as c:
                r = await c.get(f"{self.playback_url}/list", params={"path": path})
        except httpx.HTTPError:
            return None
        if r.status_code == 404:
            return []
        # A channel that has never been recorded has no folder yet: MediaMTX answers 400
        # "lstat …: no such file or directory". That means "no replays", not "server down".
        if r.status_code == 400 and "no such file" in r.text:
            return []
        if r.status_code != 200:
            return None
        items = [{"start": s["start"], "duration": s.get("duration") or 0} for s in r.json()]
        return sorted(items, key=lambda s: s["start"], reverse=True)


_client: Optional[MediaClient] = None


def get_media() -> MediaClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = MediaClient(s.mediamtx_api_url, s.mediamtx_playback_url)
    return _client
