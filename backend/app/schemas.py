from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Sport = Literal["football", "cricket", "esports", "other"]


class ChannelCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    sport: Sport = "football"
    description: str = Field(default="", max_length=2000)
    home_team: str = Field(default="", max_length=40)
    away_team: str = Field(default="", max_length=40)
    record: bool = True


class ChannelUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=120)
    sport: Optional[Sport] = None
    description: Optional[str] = Field(default=None, max_length=2000)
    home_team: Optional[str] = Field(default=None, max_length=40)
    away_team: Optional[str] = Field(default=None, max_length=40)
    home_score: Optional[int] = Field(default=None, ge=0, le=999)
    away_score: Optional[int] = Field(default=None, ge=0, le=999)
    clock_label: Optional[str] = Field(default=None, max_length=20)
    scoreboard_visible: Optional[bool] = None
    record: Optional[bool] = None


class Scoreboard(BaseModel):
    visible: bool
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    clock: str


class LiveOut(BaseModel):
    media_server: Literal["ok", "unreachable"]
    live: bool
    since: Optional[str]
    viewers: int
    recording: bool
    video_codec: Optional[str]
    audio_codec: Optional[str]
    # False when the stream carries AAC audio (RTMP/OBS): browsers can't play it over
    # WebRTC, so the player should use HLS to keep sound.
    webrtc_audio_ok: bool


class PlaybackUrls(BaseModel):
    whep: str
    hls: str


class ChannelOut(BaseModel):
    slug: str
    title: str
    sport: Sport
    description: str
    record: bool
    created_at: datetime
    last_live_at: Optional[datetime]
    scoreboard: Scoreboard
    playback: PlaybackUrls
    status: LiveOut


class IngestOut(BaseModel):
    stream_key: str
    rtmp_server: str
    rtmp_stream_key: str
    srt_url: str
    whip_url: str
    whip_username: str
    whip_password: str


class ChannelCreated(BaseModel):
    channel: ChannelOut
    manage_token: str
    ingest: IngestOut


class Recording(BaseModel):
    start: str
    duration: float
    url: str


class MediaAuthRequest(BaseModel):
    """Payload MediaMTX POSTs to the auth hook for every publish/read."""

    user: str = ""
    password: str = ""
    token: str = ""
    ip: str = ""
    action: str
    path: str = ""
    protocol: str = ""
    id: Optional[str] = None
    query: str = ""


class ChannelList(BaseModel):
    items: List[ChannelOut]
