"""Database tables (SQLAlchemy ORM models)."""
import enum
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, false as sa_false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    admin = "admin"
    organizer = "organizer"
    captain = "captain"
    player = "player"
    scorer = "scorer"
    viewer = "viewer"


class TournamentFormat(str, enum.Enum):
    knockout = "knockout"
    league = "league"
    groups = "groups"  # round-robin groups, then a knockout


class TournamentStatus(str, enum.Enum):
    draft = "draft"
    registration_open = "registration_open"
    registration_closed = "registration_closed"
    in_progress = "in_progress"
    completed = "completed"


class TeamStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    changes_requested = "changes_requested"


class MatchStatus(str, enum.Enum):
    """scheduled → live → finished → completed.

    live: the scorer is recording events. finished: the scorer has ended it and the result waits
    for the organizer. completed: the result is confirmed (bracket, standings and the champion
    only ever look at completed matches). A result typed in directly goes straight to completed.
    """
    scheduled = "scheduled"
    live = "live"
    finished = "finished"
    completed = "completed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.viewer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    sport: Mapped[str] = mapped_column(String(50))  # e.g. football, cricket, valorant
    category: Mapped[str] = mapped_column(String(20), default="sports")  # sports | esports
    format: Mapped[TournamentFormat] = mapped_column(Enum(TournamentFormat))
    status: Mapped[TournamentStatus] = mapped_column(
        Enum(TournamentStatus), default=TournamentStatus.draft
    )
    start_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    venue: Mapped[str | None] = mapped_column(String(150), nullable=True)
    max_teams: Mapped[int] = mapped_column(Integer, default=8)
    min_squad: Mapped[int] = mapped_column(Integer, default=1)
    max_squad: Mapped[int] = mapped_column(Integer, default=20)
    rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    points_win: Mapped[int] = mapped_column(Integer, default=3)
    points_draw: Mapped[int] = mapped_column(Integer, default=1)
    points_loss: Mapped[int] = mapped_column(Integer, default=0)
    # Cricket only: the overs each side may bat (net run rate counts an all-out side as using them all).
    overs_per_innings: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Groups format only: how many groups, and how many teams go through from each to the knockout.
    group_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    advance_per_group: Mapped[int | None] = mapped_column(Integer, nullable=True)
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # Moderation: set while an admin has hidden the tournament (only its organizer and admins see it).
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    champion_team_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", use_alter=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organizer: Mapped[User] = relationship(foreign_keys=[organizer_id])
    hidden_by: Mapped[User | None] = relationship(foreign_keys=[hidden_by_id])
    teams: Mapped[list["Team"]] = relationship(
        back_populates="tournament",
        foreign_keys="Team.tournament_id",
        cascade="all, delete-orphan",
    )
    matches: Mapped[list["Match"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    follows: Mapped[list["TournamentFollow"]] = relationship(cascade="all, delete-orphan")


class TournamentFollow(Base):
    """A user following a tournament, to be told about its fixtures, results and champion."""

    __tablename__ = "tournament_follows"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int | None] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    source_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    captain_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[TeamStatus] = mapped_column(Enum(TeamStatus), default=TeamStatus.pending)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Groups format: the group this registration was drawn into ("A", "B", ...).
    group_label: Mapped[str | None] = mapped_column(String(2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tournament: Mapped[Tournament | None] = relationship(
        back_populates="teams", foreign_keys=[tournament_id]
    )
    captain: Mapped[User] = relationship()
    players: Mapped[list["Player"]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    jersey_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position: Mapped[str | None] = mapped_column(String(50), nullable=True)
    member_status: Mapped[str] = mapped_column(String(20), default="accepted")

    team: Mapped[Team] = relationship(back_populates="players")
    user: Mapped[User | None] = relationship()

    @property
    def username(self) -> str | None:
        return self.user.username if self.user else None


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    round: Mapped[int] = mapped_column(Integer)  # 1 = first round / matchday 1
    round_name: Mapped[str] = mapped_column(String(50))
    position: Mapped[int] = mapped_column(Integer)  # order within the round
    home_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    away_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    home_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    winner_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus), default=MatchStatus.scheduled)
    is_bye: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_at: Mapped[str | None] = mapped_column(String(30), nullable=True)
    venue: Mapped[str | None] = mapped_column(String(150), nullable=True)
    scorer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Knockout only: where the winner goes next
    next_match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), nullable=True)
    next_slot: Mapped[str | None] = mapped_column(String(4), nullable=True)  # "home" | "away"
    # Groups format: the group of a group-stage match (NULL = knockout match), and where an empty
    # knockout slot is filled from once the groups finish ("A1" = Group A winner, "B2" = runner-up).
    group_label: Mapped[str | None] = mapped_column(String(2), nullable=True)
    home_from: Mapped[str | None] = mapped_column(String(3), nullable=True)
    away_from: Mapped[str | None] = mapped_column(String(3), nullable=True)
    # Live scoring. `version` goes up with every change, so two scorers can't overwrite each other.
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    period: Mapped[str | None] = mapped_column(String(20), nullable=True)  # e.g. "1H", "HT", "Map 2"
    # Match clock: seconds banked while stopped, plus (now - clock_started_at) while it runs.
    clock_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    clock_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Cricket: runs are home_score / away_score; these add wickets lost and legal balls faced
    # (18.3 overs = 111 balls). no_result = abandoned: tie points each, left out of net run rate.
    home_wickets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_wickets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_balls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_balls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    batted_first_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    no_result: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())

    tournament: Mapped[Tournament] = relationship(back_populates="matches")
    home_team: Mapped[Team | None] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped[Team | None] = relationship(foreign_keys=[away_team_id])
    scorer: Mapped[User | None] = relationship(foreign_keys=[scorer_id])
    events: Mapped[list["MatchEvent"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", order_by="MatchEvent.seq"
    )


class MatchEvent(Base):
    """One thing that happened in a live match: a goal, a card, a map won, a period change.

    Events are never deleted: undo sets `voided_at`, and the score is always recomputed from the
    events that are not voided. `seq` numbers a match's events 1, 2, 3, ...; `client_id` is set by
    the scorer's device so an event re-sent after a dropped connection is stored only once.
    """

    __tablename__ = "match_events"
    __table_args__ = (
        UniqueConstraint("match_id", "seq", name="uq_match_events_match_seq"),
        UniqueConstraint("match_id", "client_id", name="uq_match_events_match_client"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))  # checked by the sport's rules, e.g. "goal"
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    player_id: Mapped[int | None] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    # Copied from the roster: editing a team replaces its player rows, the name must survive.
    player_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    value: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # e.g. 3 points
    minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period: Mapped[str | None] = mapped_column(String(20), nullable=True)
    client_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    match: Mapped[Match] = relationship(back_populates="events")
    team: Mapped[Team | None] = relationship()

    @property
    def voided(self) -> bool:
        return self.voided_at is not None


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditEntry(Base):
    """Who changed what, and what it was before. Append-only: nothing edits or deletes entries.

    Live events aren't copied here (match_events keeps them, with who recorded or undid each);
    the confirmed result is.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(40), index=True)  # e.g. "match.result_corrected"
    entity: Mapped[str] = mapped_column(String(20))  # tournament | team | match | user | channel
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tournament_id: Mapped[int | None] = mapped_column(
        ForeignKey("tournaments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    summary: Mapped[str] = mapped_column(Text)
    before: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    actor: Mapped[User | None] = relationship()
    tournament: Mapped[Tournament | None] = relationship()


# ---------- Live streaming ----------
def new_stream_key() -> str:
    return "ah_" + secrets.token_urlsafe(24)


def slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "stream"
    return f"{base}-{secrets.token_hex(2)}"


class Channel(Base):
    """A broadcast channel. One channel = one ingest path `live/<slug>` on the media server.

    Owned by the organizer/scorer who created it; the owner or an admin manages it.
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
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # The fixture being broadcast, if any: the overlay then shows its teams and official result.
    match_id: Mapped[int | None] = mapped_column(
        ForeignKey("matches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    record: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set by "Stop stream": encoders are refused (and the current one disconnected) until the
    # channel's owner allows streaming again. Viewing and replays are unaffected.
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped[User] = relationship()
    match: Mapped[Match | None] = relationship()

    @property
    def media_path(self) -> str:
        return f"live/{self.slug}"


# ---------- Sessions and password resets ----------
class RefreshToken(Base):
    """One link in a login session's refresh chain. Only a hash of the token is stored."""

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[str] = mapped_column(String(32), index=True)  # all tokens of one sign-in
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # replaced by a newer token (still accepted briefly, for tabs refreshing at the same moment)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # session ended: logout, password reset, or a replayed token. Final.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

