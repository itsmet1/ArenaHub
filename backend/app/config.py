"""App settings. Every value can be overridden with an ARENAHUB_* environment variable
(or a backend/.env file), e.g. ARENAHUB_DATABASE_URL, ARENAHUB_SECRET_KEY."""
from functools import lru_cache
from typing import List, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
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

    # AI provider settings. Credentials are not needed for local Ollama.
    ai_enabled: bool = False
    ai_provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = Field(default="qwen3:8b", min_length=1)
    ai_timeout_seconds: float = Field(default=60, gt=0)

    @field_validator("ollama_base_url")
    @classmethod
    def _validate_ollama_base_url(cls, value: str) -> str:
        value = value.strip()
        try:
            parsed = urlsplit(value)
            parsed.port
        except ValueError as exc:
            raise ValueError("ARENAHUB_OLLAMA_BASE_URL must be a valid HTTP(S) URL") from exc
        if (
            parsed.scheme not in ("http", "https")
            or parsed.hostname is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "ARENAHUB_OLLAMA_BASE_URL must be an HTTP(S) URL without credentials, query, or fragment"
            )
        return value.rstrip("/")

    @field_validator("ollama_model")
    @classmethod
    def _validate_ollama_model(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("ARENAHUB_OLLAMA_MODEL must not be empty")
        return value

    @model_validator(mode="after")
    def _require_real_secret_in_production(self):
        if self.env == "production" and (self.secret_key == DEV_SECRET or len(self.secret_key) < 32):
            raise ValueError("ARENAHUB_SECRET_KEY must be set to a random string of 32+ characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
