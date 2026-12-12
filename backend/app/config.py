"""App settings. Every value can be overridden with an ARENAHUB_* environment variable
(or a backend/.env file), e.g. ARENAHUB_DATABASE_URL, ARENAHUB_SECRET_KEY."""
from functools import lru_cache
from typing import List, Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-in-production-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ARENAHUB_", env_file=".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./arenahub.db"
    cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Auth
    secret_key: str = DEV_SECRET
    algorithm: str = "HS256"
    access_token_minutes: int = 720
    bcrypt_rounds: int = 12

    # Internal addresses the API uses to talk to MediaMTX (never exposed to browsers).
    mediamtx_api_url: str = "http://127.0.0.1:9997"
    mediamtx_playback_url: str = "http://127.0.0.1:9996"

    # Public addresses handed to broadcasters and viewers.
    public_rtmp_url: str = "rtmp://localhost:1935/live"
    public_srt_host: str = "srt://localhost:8890"
    public_webrtc_url: str = "http://localhost:8889"
    public_hls_url: str = "http://localhost:8888"
    public_playback_url: str = "http://localhost:9996"

    @model_validator(mode="after")
    def _require_real_secret_in_production(self):
        if self.env == "production" and (self.secret_key == DEV_SECRET or len(self.secret_key) < 32):
            raise ValueError("ARENAHUB_SECRET_KEY must be set to a random string of 32+ characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
