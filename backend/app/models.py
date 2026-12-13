"""Database tables (SQLAlchemy ORM models)."""
import enum
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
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


class OrganizationStatus(str, enum.Enum):
    active = "active"
    suspended = "suspended"


class OrganizationMemberRole(str, enum.Enum):
    admin = "admin"
    manager = "manager"
    staff = "staff"


class OrganizationMemberStatus(str, enum.Enum):
    active = "active"
    invited = "invited"
    suspended = "suspended"


class TournamentFormat(str, enum.Enum):
    knockout = "knockout"
    league = "league"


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
    scheduled = "scheduled"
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

    organizations_owned: Mapped[list["Organization"]] = relationship(
        back_populates="owner",
        foreign_keys="Organization.owner_user_id",
        passive_deletes="all",
    )
    organization_memberships: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="user",
        foreign_keys="OrganizationMember.user_id",
        passive_deletes="all",
    )
    organization_invitations_sent: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="invited_by",
        foreign_keys="OrganizationMember.invited_by_user_id",
        passive_deletes="all",
    )
    tournaments_created: Mapped[list["Tournament"]] = relationship(
        back_populates="organizer",
        foreign_keys="Tournament.organizer_id",
        passive_deletes="all",
    )
    tournaments_owned: Mapped[list["Tournament"]] = relationship(
        back_populates="owner_user",
        foreign_keys="Tournament.owner_user_id",
        passive_deletes="all",
    )


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    owner_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    status: Mapped[OrganizationStatus] = mapped_column(
        Enum(OrganizationStatus),
        default=OrganizationStatus.active,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(
        back_populates="organizations_owned",
        foreign_keys=[owner_user_id],
    )
    memberships: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="organization",
        cascade="all, delete-orphan",
    )
    tournaments: Mapped[list["Tournament"]] = relationship(
        back_populates="owner_organization",
        foreign_keys="Tournament.owner_organization_id",
        passive_deletes="all",
    )


class OrganizationMember(Base):
    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "user_id",
            name="uq_organization_members_organization_user",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    role: Mapped[OrganizationMemberRole] = mapped_column(
        Enum(OrganizationMemberRole),
        default=OrganizationMemberRole.staff,
    )
    status: Mapped[OrganizationMemberStatus] = mapped_column(
        Enum(OrganizationMemberStatus),
        default=OrganizationMemberStatus.invited,
    )
    invited_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(
        back_populates="organization_memberships",
        foreign_keys=[user_id],
    )
    invited_by: Mapped[User | None] = relationship(
        back_populates="organization_invitations_sent",
        foreign_keys=[invited_by_user_id],
    )


class Tournament(Base):
    __tablename__ = "tournaments"
    __table_args__ = (
        CheckConstraint(
            "(owner_user_id IS NOT NULL AND owner_organization_id IS NULL) OR "
            "(owner_user_id IS NULL AND owner_organization_id IS NOT NULL)",
            name="ck_tournaments_exactly_one_owner",
        ),
    )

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
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    owner_organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    champion_team_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", use_alter=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organizer: Mapped[User] = relationship(
        back_populates="tournaments_created",
        foreign_keys=[organizer_id],
    )
    owner_user: Mapped[User | None] = relationship(
        back_populates="tournaments_owned",
        foreign_keys=[owner_user_id],
    )
    owner_organization: Mapped[Organization | None] = relationship(
        back_populates="tournaments",
        foreign_keys=[owner_organization_id],
    )
    teams: Mapped[list["Team"]] = relationship(
        back_populates="tournament",
        foreign_keys="Team.tournament_id",
        cascade="all, delete-orphan",
    )
    matches: Mapped[list["Match"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )


@event.listens_for(Tournament, "before_insert")
def _default_individual_tournament_owner(_mapper, _connection, tournament: Tournament) -> None:
    """Keep legacy individual-tournament creators compatible with the owner constraint."""
    if (
        tournament.owner_user_id is None
        and tournament.owner_organization_id is None
        and tournament.owner_user is None
        and tournament.owner_organization is None
    ):
        tournament.owner_user_id = tournament.organizer_id


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int | None] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    source_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    captain_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[TeamStatus] = mapped_column(Enum(TeamStatus), default=TeamStatus.pending)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    tournament: Mapped[Tournament] = relationship(back_populates="matches")
    home_team: Mapped[Team | None] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped[Team | None] = relationship(foreign_keys=[away_team_id])
    scorer: Mapped[User | None] = relationship(foreign_keys=[scorer_id])


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    record: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped[User] = relationship()

    @property
    def media_path(self) -> str:
        return f"live/{self.slug}"
