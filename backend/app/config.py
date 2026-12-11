from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings can be overridden with ARENAHUB_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="ARENAHUB_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./arenahub.db"
    cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Internal addresses the API uses to talk to MediaMTX (never exposed to browsers).
    mediamtx_api_url: str = "http://127.0.0.1:9997"
    mediamtx_playback_url: str = "http://127.0.0.1:9996"

    # Public addresses handed to broadcasters and viewers.
    public_rtmp_url: str = "rtmp://localhost:1935/live"
    public_srt_host: str = "srt://localhost:8890"
    public_webrtc_url: str = "http://localhost:8889"
    public_hls_url: str = "http://localhost:8888"
    public_playback_url: str = "http://localhost:9996"


@lru_cache
def get_settings() -> Settings:
    return Settings()
