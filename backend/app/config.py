"""App settings. Every value can be overridden with an ARENAHUB_* environment variable
(or a backend/.env file), e.g. ARENAHUB_DATABASE_URL, ARENAHUB_SECRET_KEY."""
from functools import lru_cache
from typing import List, Literal

from pydantic import Field, field_validator, model_validator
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

    # Abuse limits (per minute). Sign-in, sign-up and password reset have their own, stricter
    # limits in services/rate_limit.py. Writes are counted per signed-in user, or per client address
    # for visitors; live scoring (events, undo, clock) gets a bigger budget so a busy match never stalls.
    write_limit_per_minute: int = 120
    live_write_limit_per_minute: int = 600
    guest_write_limit_per_minute: int = 30
    # Requests handled at once (the rest queue). Keep it below both the 40 worker threads and the
    # database pool (40 connections, see database.py), or a burst can deadlock them.
    max_concurrent_requests: int = 32
    # Largest request body the API accepts (the biggest real one, a full squad, is a few KB).
    max_body_bytes: int = 1_000_000

    # AI assistant (off by default). It talks to Ollama, which runs the model on your own machine:
    # no account or API key, and no question or tournament data leaves the server.
    ai_enabled: bool = False
    ai_provider: Literal["ollama"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = Field(default="qwen3:8b", min_length=1)
    # Room for the instructions, the context (services/ai/context.py), the question and the answer.
    ollama_context_tokens: int = Field(default=8192, ge=2048)
    ai_max_answer_tokens: int = Field(default=700, ge=50)
    ai_timeout_seconds: float = Field(default=120, gt=0)

    @field_validator("ollama_base_url")
    @classmethod
    def _check_ollama_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("ARENAHUB_OLLAMA_BASE_URL must be an http(s) URL")
        return value.rstrip("/")

    @model_validator(mode="after")
    def _check_production_settings(self):
        if "*" in self.cors_origins:
            # The refresh-token cookie needs credentialed CORS, which must name its origins.
            raise ValueError("ARENAHUB_CORS_ORIGINS must list the app's origins; '*' is not allowed")
        if self.env != "production":
            return self
        if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
            raise ValueError("ARENAHUB_SECRET_KEY must be set to a random string of 32+ characters in production")
        insecure = [o for o in self.cors_origins if not o.startswith("https://")]
        if insecure:
            raise ValueError(f"ARENAHUB_CORS_ORIGINS must use https:// in production (got {', '.join(insecure)})")
        if not self.app_base_url.startswith("https://"):
            raise ValueError("ARENAHUB_APP_BASE_URL must use https:// in production (it goes into reset emails)")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
