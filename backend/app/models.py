import hashlib
import re
import secrets
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_stream_key() -> str:
    return "ah_" + secrets.token_urlsafe(24)


def new_manage_token() -> str:
    return "mt_" + secrets.token_urlsafe(32)


def slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "stream"
    return f"{base}-{secrets.token_hex(2)}"


class Channel(Base):
    """A broadcast channel. One channel = one ingest path `live/<slug>` on the media server.

    Until user accounts exist (Sprint 1 of the plan), ownership is proven with a
    manage token returned once at creation. Replace with `owner_id` when auth lands.
    """

    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    sport: Mapped[str] = mapped_column(String(20), default="football")
    description: Mapped[str] = mapped_column(Text, default="")

    # Scoreboard overlay, driven from the studio and drawn over the player.
    home_team: Mapped[str] = mapped_column(String(40), default="")
    away_team: Mapped[str] = mapped_column(String(40), default="")
    home_score: Mapped[int] = mapped_column(Integer, default=0)
    away_score: Mapped[int] = mapped_column(Integer, default=0)
    clock_label: Mapped[str] = mapped_column(String(20), default="")
    scoreboard_visible: Mapped[bool] = mapped_column(Boolean, default=True)

    stream_key: Mapped[str] = mapped_column(String(64), default=new_stream_key)
    manage_token_hash: Mapped[str] = mapped_column(String(64))
    record: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_live_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def media_path(self) -> str:
        return f"live/{self.slug}"
