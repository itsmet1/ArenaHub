"""Request and response shapes (Pydantic). Validation happens here."""
from datetime import datetime, timezone
from typing import Annotated, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .models import MatchStatus, Role, TeamStatus, TournamentFormat, TournamentStatus
from .services.ai.contracts import AIContextSelection


def _as_utc(v: datetime) -> datetime:
    # Times are stored in UTC. SQLite hands them back without the offset; mark them as UTC so
    # browsers don't read them as local time (PostgreSQL keeps the offset already).
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v


UTCDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth & users ----------
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    # Public sign-up covers audience, players, and captains.
    role: Literal["viewer", "player", "captain"] = "viewer"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=6, max_length=128)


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


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RoleUpdate(BaseModel):
    role: Role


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
    # Cricket only (left out: 20). Ignored for other sports.
    overs_per_innings: int | None = Field(default=None, ge=1, le=50)
    # Groups format only (left out: 2 groups, 2 going through from each). Ignored for other formats.
    group_count: int | None = Field(default=None, ge=2, le=8)
    advance_per_group: int | None = Field(default=None, ge=1, le=4)

    @model_validator(mode="after")
    def check_squad(self):
        if self.min_squad > self.max_squad:
            raise ValueError("min_squad can't be larger than max_squad")
        return self

    @model_validator(mode="after")
    def cricket_defaults(self):
        from .services.sports import CRICKET_POINTS, DEFAULT_OVERS, is_cricket

        if not is_cricket(self.sport):
            self.overs_per_innings = None
            return self
        if self.overs_per_innings is None:
            self.overs_per_innings = DEFAULT_OVERS
        # Cricket tables usually give 2 for a win and 1 for a tie or no result.
        if not {"points_win", "points_draw", "points_loss"} & self.model_fields_set:
            self.points_win, self.points_draw, self.points_loss = CRICKET_POINTS
        return self

    @model_validator(mode="after")
    def group_defaults(self):
        from .services.groups import DEFAULT_ADVANCE, DEFAULT_GROUPS, settings_problem

        if self.format != TournamentFormat.groups:
            self.group_count = self.advance_per_group = None
            return self
        self.group_count = self.group_count or DEFAULT_GROUPS
        self.advance_per_group = self.advance_per_group or DEFAULT_ADVANCE
        problem = settings_problem(self.group_count, self.advance_per_group, self.max_teams)
        if problem:
            raise ValueError(problem)
        return self


class TournamentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=150)
    start_date: str | None = None
    end_date: str | None = None
    venue: str | None = None
    rules: str | None = None
    max_teams: int | None = Field(default=None, ge=2, le=64)
    overs_per_innings: int | None = Field(default=None, ge=1, le=50)  # cricket only
    group_count: int | None = Field(default=None, ge=2, le=8)  # groups format only
    advance_per_group: int | None = Field(default=None, ge=1, le=4)  # groups format only

    @field_validator("name", "max_teams", "overs_per_innings", "group_count", "advance_per_group")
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
    overs_per_innings: int | None
    group_count: int | None = None
    advance_per_group: int | None = None
    organizer: UserBrief
    champion_team_id: int | None
    approved_teams: int = 0
    pending_teams: int = 0
    followers: int = 0  # how many users follow it (never who)
    following: bool = False  # whether the signed-in user follows it
    # Moderation (only its organizer and admins can see a hidden tournament at all)
    hidden_at: UTCDatetime | None = None
    hidden_reason: str | None = None
    hidden_by: UserBrief | None = None
    created_at: UTCDatetime


# ---------- Teams ----------
class PlayerIn(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    jersey_number: int | None = Field(default=None, ge=0, le=999)
    position: str | None = Field(default=None, max_length=50)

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
    group_label: str | None = None
    captain: UserBrief
    players: list[PlayerOut]
    created_at: UTCDatetime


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
    # Groups format: the group of a group-stage match (null = knockout), and where an empty knockout
    # slot is filled from once the groups finish ("A1" = Group A winner, "B2" = Group B runner-up).
    group_label: str | None = None
    home_from: str | None = None
    away_from: str | None = None
    # Cricket only (null otherwise): runs are the scores above; balls are legal deliveries.
    home_wickets: int | None = None
    away_wickets: int | None = None
    home_balls: int | None = None
    away_balls: int | None = None
    batted_first_team_id: int | None = None
    no_result: bool = False
    knockout: bool = False  # needs a winner (a knockout match, also the knockout after groups)
    overs_per_innings: int | None = None  # set only for cricket matches
    result_text: str | None = None  # cricket: "CSE Strikers won by 23 runs", "No result", ...
    live_text: str | None = None  # cricket while live: "Civil Royals need 5 from 9 balls · RRR 3.33"

    @model_validator(mode="wrap")
    @classmethod
    def _cricket(cls, data, handler):
        out = handler(data)
        tournament = getattr(data, "tournament", None)  # only when built from a Match row
        if tournament is not None:
            from .services.cricket import live_text, result_text
            from .services.fixtures import is_knockout_match

            out.knockout = is_knockout_match(data)
            from .services.sports import DEFAULT_OVERS, is_cricket

            if is_cricket(tournament.sport):
                out.overs_per_innings = tournament.overs_per_innings or DEFAULT_OVERS
                out.result_text = result_text(data)
                out.live_text = live_text(data)
        return out


class MatchWithTournament(MatchOut):
    tournament_name: str


class MatchUpdate(BaseModel):
    # ISO 8601 with a UTC offset, e.g. "2026-12-16T15:00+06:00"; null clears it.
    scheduled_at: str | None = None
    venue: str | None = None
    scorer_id: int | None = None

    @field_validator("scheduled_at")
    @classmethod
    def _kickoff_with_time_zone(cls, v: str | None) -> str | None:
        from .services.match_times import normalize_kickoff

        return None if v is None or not v.strip() else normalize_kickoff(v)


class ResultIn(BaseModel):
    # Runs in cricket. Left out only for a cricket match with no result.
    home_score: int | None = Field(default=None, ge=0, le=999)
    away_score: int | None = Field(default=None, ge=0, le=999)
    # Knockout only: needed when the score is level (e.g. decided on penalties or a super over).
    winner_team_id: int | None = None
    # Cricket only (required there unless no_result): wickets lost, overs faced as "18.3", batting order.
    home_wickets: int | None = Field(default=None, ge=0, le=10)
    away_wickets: int | None = Field(default=None, ge=0, le=10)
    home_overs: str | None = Field(default=None, max_length=6)
    away_overs: str | None = Field(default=None, max_length=6)
    batted_first_team_id: int | None = None
    no_result: bool = False  # cricket: abandoned, e.g. rain

    @model_validator(mode="after")
    def _scores_unless_no_result(self):
        if not self.no_result and (self.home_score is None or self.away_score is None):
            raise ValueError("Enter both scores")
        return self


class EventIn(BaseModel):
    kind: str = Field(min_length=1, max_length=20)  # e.g. "goal", "yellow", "map_win", "point", "period"
    team_id: int | None = None
    player_id: int | None = None
    value: int = Field(default=1, ge=0, le=10)  # points sports: 1, 2 or 3; cricket runs: 0 (a dot ball) to 7
    minute: int | None = Field(default=None, ge=0, le=300)  # filled from the match clock when left out
    period: str | None = Field(default=None, max_length=20)  # only for kind "period"
    # Set by the scorer's device; sending the same id again returns the first event instead of a copy.
    client_id: str | None = Field(default=None, max_length=64)


class ClockIn(BaseModel):
    action: Literal["start", "stop", "set"]
    seconds: int | None = Field(default=None, ge=0, le=6 * 3600)  # for "set"


class ConfirmIn(BaseModel):
    # Knockout only, when the score is level (e.g. decided on penalties or a super over).
    winner_team_id: int | None = None
    no_result: bool = False  # cricket league only: abandoned, e.g. rain stopped play


class EventOut(ORM):
    id: int
    seq: int
    kind: str
    team_id: int | None
    player_id: int | None
    player_name: str | None
    value: int
    minute: int | None
    period: str | None
    created_at: UTCDatetime
    voided: bool


class RosterPlayer(ORM):
    id: int
    name: str
    jersey_number: int | None
    position: str | None


class MatchLive(MatchOut):
    """One match with everything a live page or scorer console needs."""
    version: int
    period: str | None
    clock_seconds: int  # at the moment of this response
    clock_running: bool
    started_at: UTCDatetime | None
    finished_at: UTCDatetime | None
    tournament_name: str
    tournament_format: TournamentFormat
    sport: str
    rules: dict | None  # None: no live scoring for this sport (enter the result instead)
    events: List[EventOut]
    can_score: bool
    can_confirm: bool
    # Only for people who may score (to pick a goal's scorer); empty for everyone else.
    home_players: List[RosterPlayer] = []
    away_players: List[RosterPlayer] = []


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
    # Cricket: goals_for / goals_against hold runs. NRR is rounded to 3 places (None: no overs yet).
    no_result: int = 0
    balls_faced: int = 0
    balls_bowled: int = 0
    nrr: float | None = None


class StatLeader(BaseModel):
    team_name: str
    value: int


class GroupTable(BaseModel):
    label: str  # "A"
    table: list[StandingRow]
    advance: int  # the top this many go through to the knockout
    complete: bool  # every match of the group is completed


class StandingsOut(BaseModel):
    table: list[StandingRow]  # empty for the groups format: see groups
    groups: list[GroupTable] = []
    most_wins: StatLeader | None
    best_attack: StatLeader | None
    best_defence: StatLeader | None
    matches_played: int
    matches_total: int
    cricket: bool = False  # ranked by points, then net run rate


class PlayerStat(BaseModel):
    player_name: str
    team_id: int
    team_name: str
    value: int  # goals, maps or points, per the sport's score_unit
    matches: int


class TeamCards(BaseModel):
    team_id: int
    team_name: str
    yellow: int = 0
    red: int = 0


class StatsOut(BaseModel):
    score_unit: str | None  # None: no live scoring for this sport, so no stats
    top_scorers: list[PlayerStat]
    cards: list[TeamCards]
    matches_with_events: int


# ---------- Notifications ----------
class NotificationOut(ORM):
    id: int
    type: str
    message: str
    link: str | None
    is_read: bool
    created_at: UTCDatetime


# ---------- AI assistant ----------
AI_CHAT_MAX_MESSAGE_CHARS = 2000


class AIStatus(BaseModel):
    enabled: bool


class AIChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=AI_CHAT_MAX_MESSAGE_CHARS)
    context: AIContextSelection = Field(default_factory=AIContextSelection)


class AIChatResponse(BaseModel):
    reply: str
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
    # Optional fixture this stream shows (see ChannelUpdate.match_id).
    match_id: Optional[int] = None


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
    # Link the stream to a fixture (organizer of its tournament, its assigned scorer, or an admin);
    # null unlinks. While linked, the overlay shows the fixture's teams and, once confirmed, its result.
    match_id: Optional[int] = None


class Scoreboard(BaseModel):
    visible: bool
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    clock: str
    # True when the score is the linked fixture's confirmed result rather than typed in the studio.
    official: bool = False
    # Where the score comes from: "studio" (typed in), "live" (the linked match's scorer) or "official".
    source: Literal["studio", "live", "official"] = "studio"
    # Live matches only: the period and the match clock, which viewers run on from this snapshot.
    period: Optional[str] = None
    clock_seconds: Optional[int] = None
    clock_running: bool = False
    # Cricket only: wickets next to the runs, and one line about the match (the chase, or the result).
    home_wickets: Optional[int] = None
    away_wickets: Optional[int] = None
    note: Optional[str] = None


class MatchLink(BaseModel):
    """The fixture a stream is linked to (also offered as a choice in the studio)."""

    id: int
    tournament_id: int
    tournament_name: str
    round_name: str
    home_team: str
    away_team: str
    status: MatchStatus
    scheduled_at: Optional[str]
    home_score: Optional[int]
    away_score: Optional[int]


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
    created_at: UTCDatetime
    last_live_at: Optional[UTCDatetime]
    scoreboard: Scoreboard
    match: Optional[MatchLink] = None
    playback: PlaybackUrls
    status: LiveOut
    # "Stop stream": encoders are refused until the owner allows streaming again.
    stopped_at: Optional[UTCDatetime] = None
    # True for the owner/admin and for the organizer of the linked fixture's tournament.
    can_stop: bool = False


class ChannelStopped(BaseModel):
    channel: ChannelOut
    # True: the encoder was disconnected; False: nothing was publishing; None: media server unreachable.
    kicked: Optional[bool]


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


# ---------- Audit log ----------
class TournamentBrief(ORM):
    id: int
    name: str


class AuditOut(ORM):
    id: int
    action: str
    entity: str
    entity_id: int | None
    tournament_id: int | None
    tournament: TournamentBrief | None  # None once the tournament (a draft) is deleted
    actor: UserBrief | None
    summary: str
    before: dict | None
    after: dict | None
    created_at: UTCDatetime


class HideIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 5:
            raise ValueError("Give a reason of at least 5 characters")
        return v
