"""Request and response shapes (Pydantic). Validation happens here."""
import re
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .models import (
    MatchStatus,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    TeamStatus,
    TournamentFormat,
    TournamentStatus,
)
from .services.ai.contracts import AIContextSelection


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth & users ----------
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    # Public sign-up covers audience, players, and captains.
    role: Literal["viewer", "player", "captain"] = "viewer"

    @field_validator("password")
    @classmethod
    def _validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    name: str
    username: str
    email: str
    role: Role
    is_active: bool


class UserBrief(ORM):
    id: int
    name: str
    username: str


class ScorerOption(ORM):
    id: int
    name: str
    role: Role


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RoleUpdate(BaseModel):
    role: Role


# ---------- Organizations ----------
class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=150)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Name can't be empty")
        return name

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        slug = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("Slug may contain lowercase letters, numbers, and single hyphens")
        return slug


class OrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=150)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("name", "slug")
    @classmethod
    def reject_null_required_values(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("can't be empty")
        return value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        name = value.strip()
        if not name:
            raise ValueError("Name can't be empty")
        return name

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return value
        slug = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("Slug may contain lowercase letters, numbers, and single hyphens")
        return slug


class OrganizationOut(ORM):
    id: int
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    owner_user_id: int
    status: OrganizationStatus
    created_at: datetime


class OrganizationBrief(ORM):
    id: int
    name: str
    slug: str


class OrganizationMemberInviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: OrganizationMemberRole


class OrganizationMemberRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: OrganizationMemberRole


class OrganizationMemberOut(BaseModel):
    id: int
    user_id: int
    name: str
    username: str
    email: EmailStr
    role: OrganizationMemberRole
    status: OrganizationMemberStatus
    joined_at: datetime | None


class OrganizationInvitationOut(BaseModel):
    id: int
    organization_id: int
    organization_name: str
    inviter: UserBrief | None
    role: OrganizationMemberRole
    created_at: datetime


# ---------- Tournaments ----------
class TournamentIn(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    sport: str = Field(min_length=2, max_length=50)
    category: Literal["sports", "esports"] = "sports"
    format: TournamentFormat
    start_date: str | None = None
    end_date: str | None = None
    venue: str | None = None
    max_teams: int = Field(default=8, ge=2, le=64)
    min_squad: int = Field(default=1, ge=1, le=50)
    max_squad: int = Field(default=20, ge=1, le=50)
    rules: str | None = None
    points_win: int = Field(default=3, ge=0, le=10)
    points_draw: int = Field(default=1, ge=0, le=10)
    points_loss: int = Field(default=0, ge=0, le=10)
    owner_organization_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check_squad(self):
        if self.min_squad > self.max_squad:
            raise ValueError("min_squad can't be larger than max_squad")
        return self


class TournamentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=150)
    start_date: str | None = None
    end_date: str | None = None
    venue: str | None = None
    rules: str | None = None
    max_teams: int | None = Field(default=None, ge=2, le=64)

    @field_validator("name", "max_teams")
    @classmethod
    def _not_null(cls, v):
        # Leaving a field out means "don't change it"; an explicit null can't clear a required field.
        if v is None:
            raise ValueError("can't be empty")
        return v


class StatusUpdate(BaseModel):
    status: TournamentStatus


class TournamentOut(ORM):
    id: int
    name: str
    sport: str
    category: str
    format: TournamentFormat
    status: TournamentStatus
    start_date: str | None
    end_date: str | None
    venue: str | None
    max_teams: int
    min_squad: int
    max_squad: int
    rules: str | None
    points_win: int
    points_draw: int
    points_loss: int
    organizer: UserBrief
    owner_user: UserBrief | None
    owner_organization: OrganizationBrief | None
    champion_team_id: int | None
    approved_teams: int = 0
    pending_teams: int = 0
    created_at: datetime


# ---------- Teams ----------
class PlayerIn(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    jersey_number: int | None = Field(default=None, ge=0, le=999)
    position: str | None = Field(default=None, max_length=50)

    @field_validator("username", "name")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value must not be blank")
        return stripped

    @model_validator(mode="after")
    def require_username_or_name(self):
        if not self.username and not self.name:
            raise ValueError("Provide either a username or a name")
        return self


class PlayerOut(ORM):
    id: int
    name: str
    username: str | None = None
    jersey_number: int | None
    position: str | None
    member_status: str = "accepted"


class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    players: list[PlayerIn]


class TeamRegistration(BaseModel):
    team_id: int | None = None
    name: str | None = Field(default=None, min_length=2, max_length=100)
    players: list[PlayerIn] | None = None

    @model_validator(mode="after")
    def require_team_or_details(self):
        if self.team_id is None and (not self.name or self.players is None):
            raise ValueError("Provide team_id or team name and players")
        return self


class TeamReview(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    note: str | None = None


class TeamOut(ORM):
    id: int
    tournament_id: int | None
    source_team_id: int | None = None
    name: str
    status: TeamStatus
    review_note: str | None
    captain: UserBrief
    players: list[PlayerOut]
    created_at: datetime


class TeamBrief(ORM):
    id: int
    name: str


# ---------- Matches ----------
class MatchOut(ORM):
    id: int
    tournament_id: int
    round: int
    round_name: str
    position: int
    home_team: TeamBrief | None
    away_team: TeamBrief | None
    home_score: int | None
    away_score: int | None
    winner_team_id: int | None
    status: MatchStatus
    is_bye: bool
    scheduled_at: str | None
    venue: str | None
    scorer: UserBrief | None
    next_match_id: int | None


class MatchWithTournament(MatchOut):
    tournament_name: str


class MatchUpdate(BaseModel):
    scheduled_at: str | None = None
    venue: str | None = None
    scorer_id: int | None = None


class ResultIn(BaseModel):
    home_score: int = Field(ge=0, le=999)
    away_score: int = Field(ge=0, le=999)
    # Knockout only: needed when the score is level (e.g. decided on penalties).
    winner_team_id: int | None = None


class GenerateFixturesIn(BaseModel):
    shuffle: bool = False
    double_round_robin: bool = False


# ---------- Standings ----------
class StandingRow(BaseModel):
    team_id: int
    team_name: str
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    goals_for: int = 0
    goals_against: int = 0
    goal_difference: int = 0
    points: int = 0


class StatLeader(BaseModel):
    team_name: str
    value: int


class StandingsOut(BaseModel):
    table: list[StandingRow]
    most_wins: StatLeader | None
    best_attack: StatLeader | None
    best_defence: StatLeader | None
    matches_played: int
    matches_total: int


# ---------- Notifications ----------
class NotificationOut(ORM):
    id: int
    type: str
    message: str
    link: str | None
    is_read: bool
    created_at: datetime


# ---------- AI ----------
AI_CHAT_MAX_MESSAGE_CHARS = 4000


class AIChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=AI_CHAT_MAX_MESSAGE_CHARS)
    context: AIContextSelection = Field(default_factory=AIContextSelection)

    @field_validator("message")
    @classmethod
    def _require_nonblank_message(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("Message must not be blank")
        return message


class AIChatResponse(BaseModel):
    reply: str
    provider: str
    model: str


# ---------- Live streaming ----------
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
    owner: UserBrief
    # True when the requesting user may open the studio (owner or admin).
    can_manage: bool = False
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
