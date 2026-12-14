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

    # Auth: a short-lived access token (sent as a Bearer header) plus a long-lived refresh token in an
    # httpOnly cookie that silently renews it; refresh tokens rotate on every use.
    secret_key: str = DEV_SECRET
    algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    bcrypt_rounds: int = 12

    # Password reset links: where they point, how long they last, and how they are sent.
    # Without SMTP settings the link is written to the API log (fine for local development).
    app_base_url: str = "http://localhost:3000"
    password_reset_minutes: int = 30
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "ArenaHub <no-reply@arenahub.local>"
    smtp_starttls: bool = True
    # Development: without SMTP, also append every email to this file (e.g. to grab a reset link).
    mail_outbox: str = ""

    # Internal addresses the API uses to talk to MediaMTX (never exposed to browsers).
    mediamtx_api_url: str = "http://127.0.0.1:9997"
    mediamtx_playback_url: str = "http://127.0.0.1:9996"

    # Public addresses handed to broadcasters and viewers.
    # RTMP/SRT go straight to MediaMTX, so they need a host other devices can reach.
    public_rtmp_url: str = "rtmp://localhost:1935/live"
    public_srt_host: str = "srt://localhost:8890"
    # WebRTC signalling, HLS and replays are served under the web app's own origin (the Vite dev
    # server proxies /media/*; in production the reverse proxy does), so they work over http and
    # https and from any device that can open the site. Absolute URLs also work.
    public_webrtc_url: str = "/media/webrtc"
    public_hls_url: str = "/media/hls"
    public_playback_url: str = "/media/playback"

    @model_validator(mode="after")
    def _require_real_secret_in_production(self):
        if self.env == "production" and (self.secret_key == DEV_SECRET or len(self.secret_key) < 32):
            raise ValueError("ARENAHUB_SECRET_KEY must be set to a random string of 32+ characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
