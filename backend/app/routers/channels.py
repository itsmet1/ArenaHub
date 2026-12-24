from typing import List, Optional
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..database import get_db
from ..services import cricket, scoring
from ..services.audit import audit
from ..services.moderation import can_view
from ..services.sports import is_cricket
from ..services.media import LiveStatus, MediaClient, get_media
from ..models import (
    Channel,
    Match,
    MatchStatus,
    Role,
    Tournament,
    TournamentStatus,
    User,
    new_stream_key,
    slugify,
    utcnow,
)
from ..schemas import (
    ChannelCreate,
    ChannelCreated,
    ChannelList,
    ChannelOut,
    ChannelStopped,
    ChannelUpdate,
    IngestOut,
    LiveOut,
    MatchLink,
    PlaybackUrls,
    Recording,
    Scoreboard,
    UserBrief,
)
from ..security import get_current_user, get_optional_user, require_roles

router = APIRouter(prefix="/channels", tags=["channels"])

WHIP_USER = "publisher"


def can_manage(user: Optional[User], ch: Channel) -> bool:
    return user is not None and (user.role == Role.admin or user.id == ch.owner_id)


def log_channel(db: Session, user: User, ch: Channel, action: str, summary: str) -> None:
    """Audit a stop/resume; filed under the linked match's tournament, if any."""
    audit(db, user, action, summary, entity="channel", entity_id=ch.id,
          tournament=ch.match.tournament_id if ch.match else None,
          before={"stopped": action == "channel.resumed"}, after={"stopped": action == "channel.stopped"})


def can_stop(user: Optional[User], ch: Channel) -> bool:
    """The channel's owner or an admin, and the organizer whose fixture the stream shows (so
    confirming a result can end its broadcast)."""
    if can_manage(user, ch):
        return True
    m = ch.match
    return user is not None and m is not None and user.id == m.tournament.organizer_id


def match_link(m: Match) -> MatchLink:
    return MatchLink(
        id=m.id,
        tournament_id=m.tournament_id,
        tournament_name=m.tournament.name,
        round_name=m.round_name,
        home_team=m.home_team.name if m.home_team else "TBD",
        away_team=m.away_team.name if m.away_team else "TBD",
        status=m.status,
        scheduled_at=m.scheduled_at,
        home_score=m.home_score,
        away_score=m.away_score,
    )


def shown_match(ch: Channel, user: Optional[User]) -> Optional[Match]:
    """The linked fixture, unless its tournament is hidden from this user: the stream keeps
    playing, just without the fixture (the overlay falls back to what the studio typed)."""
    m = ch.match
    return m if m is not None and can_view(user, m.tournament) else None


def scoreboard_for(ch: Channel, m: Optional[Match] = None) -> Scoreboard:
    """The overlay. A linked fixture supplies the team names. While its scorer is scoring it live
    (or the result waits for confirmation), the live score, period and clock replace the ones typed
    in the studio; once the result is confirmed, the official score does."""
    board = Scoreboard(
        visible=ch.scoreboard_visible,
        home_team=ch.home_team,
        away_team=ch.away_team,
        home_score=ch.home_score,
        away_score=ch.away_score,
        clock=ch.clock_label,
    )
    if m is not None:
        board.home_team = m.home_team.name if m.home_team else "TBD"
        board.away_team = m.away_team.name if m.away_team else "TBD"
        if m.status == MatchStatus.completed and m.home_score is not None and m.away_score is not None:
            board.home_score, board.away_score, board.official = m.home_score, m.away_score, True
            board.source = "official"
        elif m.status in (MatchStatus.live, MatchStatus.finished):
            board.home_score, board.away_score = m.home_score or 0, m.away_score or 0
            board.source = "live"
            board.period = m.period
            rules = scoring.rules_of(m)
            if rules is not None and rules.uses_clock:
                board.clock_seconds = scoring.clock_now(m)
                board.clock_running = m.clock_started_at is not None
            board.clock = m.period or ("Full-time" if m.status == MatchStatus.finished else "")
        if is_cricket(m.tournament.sport) and board.source != "studio":
            board.home_wickets, board.away_wickets = m.home_wickets, m.away_wickets
            if board.source == "official":
                board.note = cricket.result_text(m)
                board.clock = "Result"
            else:
                board.note = cricket.live_text(m)
                batting = cricket.batting_side(m)
                if batting is not None:
                    balls = m.home_balls if batting == "home" else m.away_balls
                    board.clock = f"{cricket.overs_from_balls(balls or 0)} ov"
    return board


def may_link(user: User, m: Match) -> bool:
    """Who may put a fixture on a stream: its organizer, its assigned scorer, or an admin."""
    return (
        user.role == Role.admin
        or user.id == m.tournament.organizer_id
        or (user.role == Role.scorer and m.scorer_id == user.id and m.tournament.hidden_at is None)
    )


def resolve_match(db: Session, user: User, match_id: int) -> Match:
    m = db.get(Match, match_id)
    if m is None or not can_view(user, m.tournament):  # a draft's or hidden tournament's match
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    if m.is_bye:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A bye isn't played, so it can't be streamed")
    if not may_link(user, m):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Only the tournament's organizer or the match's scorer can link this match")
    return m


def to_out(ch: Channel, st: LiveStatus, s: Settings, user: Optional[User] = None) -> ChannelOut:
    return ChannelOut(
        slug=ch.slug,
        owner=UserBrief.model_validate(ch.owner),
        can_manage=can_manage(user, ch),
        can_stop=can_stop(user, ch),
        stopped_at=ch.stopped_at,
        title=ch.title,
        sport=ch.sport,  # type: ignore[arg-type]
        description=ch.description,
        record=ch.record,
        created_at=ch.created_at,
        last_live_at=ch.last_live_at,
        scoreboard=scoreboard_for(ch, shown_match(ch, user)),
        match=match_link(m) if (m := shown_match(ch, user)) else None,
        playback=PlaybackUrls(
            whep=f"{s.public_webrtc_url}/{ch.media_path}/whep",
            hls=f"{s.public_hls_url}/{ch.media_path}/index.m3u8",
        ),
        status=LiveOut(
            media_server="ok" if st.reachable else "unreachable",
            live=st.live,
            since=st.since,
            viewers=st.viewers,
            recording=st.recording,
            video_codec=st.video_codec,
            audio_codec=st.audio_codec,
            webrtc_audio_ok=st.webrtc_audio_ok,
        ),
    )


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def reachable_url(url: str, request: Request | None) -> str:
    """RTMP/SRT go straight to MediaMTX, so they need an address the encoder can reach. If they are
    left at the default (localhost) but the site was opened at another address (a phone on
    http://10.99.57.44:3000), use that host: it changes with every network, so no fixed IP to keep
    up to date. A configured public host is always kept as it is."""
    parts = urlsplit(url)
    if request is None or parts.hostname not in LOCAL_HOSTS:
        return url
    visitor = request.url.hostname  # from the Host header (kept by the Vite proxy and nginx)
    if not visitor or visitor in LOCAL_HOSTS:
        return url
    host = f"[{visitor}]" if ":" in visitor else visitor
    return parts._replace(netloc=f"{host}:{parts.port}" if parts.port else host).geturl()


def ingest_for(ch: Channel, s: Settings, request: Request | None = None) -> IngestOut:
    return IngestOut(
        stream_key=ch.stream_key,
        rtmp_server=reachable_url(s.public_rtmp_url, request),
        rtmp_stream_key=f"{ch.slug}?key={ch.stream_key}",
        srt_url=f"{reachable_url(s.public_srt_host, request)}?streamid=publish:{ch.media_path}:{WHIP_USER}:{ch.stream_key}",
        whip_url=f"{s.public_webrtc_url}/{ch.media_path}/whip",
        whip_username=WHIP_USER,
        whip_password=ch.stream_key,
    )


def get_channel(slug: str, db: Session = Depends(get_db)) -> Channel:
    ch = db.scalar(select(Channel).where(Channel.slug == slug))
    if ch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Channel not found")
    return ch


def owned_channel(
    ch: Channel = Depends(get_channel),
    user: User = Depends(get_current_user),
) -> Channel:
    """The channel, if the logged-in user owns it (or is an admin)."""
    if not can_manage(user, ch):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only this channel's owner can do this")
    return ch


@router.get("", response_model=ChannelList)
async def list_channels(
    mine: bool = False,
    tournament_id: Optional[int] = None,
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: Optional[User] = Depends(get_optional_user),
):
    query = select(Channel).order_by(Channel.created_at.desc()).limit(200)
    if mine:
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Log in to see your channels")
        query = query.where(Channel.owner_id == user.id)
    if tournament_id is not None:
        # Streams of this tournament's fixtures (the fixture list shows "Watch" links).
        query = query.join(Match, Channel.match_id == Match.id).where(Match.tournament_id == tournament_id)
    channels = db.scalars(query).all()
    statuses = await media.all_statuses()
    items = []
    for ch in channels:
        if statuses is None:
            st = LiveStatus(reachable=False)
        else:
            st = statuses.get(ch.media_path) or LiveStatus()
        items.append(to_out(ch, st, s, user))
    # Live channels first, then most recently live, then newest.
    items.sort(key=lambda c: (not c.status.live, -(c.last_live_at or c.created_at).timestamp()))
    return ChannelList(items=items)


@router.post("", response_model=ChannelCreated, status_code=status.HTTP_201_CREATED)
async def create_channel(
    body: ChannelCreate,
    request: Request,
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: User = Depends(require_roles(Role.organizer, Role.scorer)),
):
    match = resolve_match(db, user, body.match_id) if body.match_id is not None else None
    ch = Channel(
        match=match,
        slug=slugify(body.title),
        title=body.title.strip(),
        sport=body.sport,
        description=body.description.strip(),
        home_team=body.home_team.strip(),
        away_team=body.away_team.strip(),
        record=body.record,
        owner_id=user.id,
    )
    db.add(ch)
    db.commit()
    await media.set_recording(ch.media_path, ch.record)
    st = await media.path_status(ch.media_path)
    return ChannelCreated(channel=to_out(ch, st, s, user), ingest=ingest_for(ch, s, request))


@router.get("/linkable-matches", response_model=List[MatchLink])
def linkable_matches(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.organizer, Role.scorer)),
):
    """Fixtures the user may put on a stream: not yet played, in a tournament with published
    fixtures, and organized by them / assigned to them (admins: all)."""
    query = (
        select(Match)
        .join(Tournament, Match.tournament_id == Tournament.id)
        .where(
            Match.is_bye.is_(False),
            Match.status != MatchStatus.completed,
            Tournament.status.in_([TournamentStatus.registration_closed, TournamentStatus.in_progress]),
        )
        .order_by(Tournament.name, Match.round, Match.position)
        .limit(300)
    )
    if user.role != Role.admin:
        query = query.where((Tournament.organizer_id == user.id) | (Match.scorer_id == user.id))
    return [match_link(m) for m in db.scalars(query).all() if may_link(user, m)]


@router.get("/{slug}", response_model=ChannelOut)
async def read_channel(
    ch: Channel = Depends(get_channel),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: Optional[User] = Depends(get_optional_user),
):
    return to_out(ch, await media.path_status(ch.media_path), s, user)


@router.patch("/{slug}", response_model=ChannelOut)
async def update_channel(
    body: ChannelUpdate,
    ch: Channel = Depends(owned_channel),
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
):
    data = body.model_dump(exclude_unset=True)
    if "match_id" in data:
        match_id = data.pop("match_id")
        if match_id is None:
            ch.match = None
        elif match_id != ch.match_id:
            ch.match = resolve_match(db, user, match_id)
    if "clock_label" in data:
        data["clock_label"] = data["clock_label"] or ""
    for k, v in data.items():
        if v is not None:
            setattr(ch, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    if "record" in data and data["record"] is not None:
        await media.set_recording(ch.media_path, ch.record)
    return to_out(ch, await media.path_status(ch.media_path), s, user)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_channel(
    ch: Channel = Depends(owned_channel),
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
):
    path = ch.media_path
    db.delete(ch)
    db.commit()
    await media.remove_path_config(path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{slug}/ingest", response_model=IngestOut)
def read_ingest(request: Request, ch: Channel = Depends(owned_channel), s: Settings = Depends(get_settings)):
    return ingest_for(ch, s, request)


@router.post("/{slug}/rotate-key", response_model=IngestOut)
def rotate_key(
    request: Request,
    ch: Channel = Depends(owned_channel),
    db: Session = Depends(get_db),
    s: Settings = Depends(get_settings),
):
    """New stream key. Encoders using the old key are refused on their next connect."""
    ch.stream_key = new_stream_key()
    ch.updated_at = utcnow()
    db.commit()
    return ingest_for(ch, s, request)


@router.post("/{slug}/stop", response_model=ChannelStopped)
async def stop_channel(
    ch: Channel = Depends(get_channel),
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
):
    """End the broadcast: disconnect the encoder (OBS, phone app or browser) and refuse it until
    the owner allows streaming again, so it can't simply reconnect."""
    if not can_stop(user, ch):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the channel's owner or the fixture's organizer can stop it")
    if ch.stopped_at is None:
        ch.stopped_at = utcnow()
        log_channel(db, user, ch, "channel.stopped", f"Stopped the stream {ch.title}")
        db.commit()
    kicked = await media.kick_publisher(ch.media_path)
    return ChannelStopped(channel=to_out(ch, await media.path_status(ch.media_path), s, user), kicked=kicked)


@router.post("/{slug}/resume", response_model=ChannelOut)
async def resume_channel(
    ch: Channel = Depends(owned_channel),
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
):
    """Allow encoders to publish again after a stop."""
    if ch.stopped_at is not None:
        log_channel(db, user, ch, "channel.resumed", f"Allowed the stream {ch.title} again")
    ch.stopped_at = None
    db.commit()
    return to_out(ch, await media.path_status(ch.media_path), s, user)


@router.get("/{slug}/recordings", response_model=List[Recording])
async def list_recordings(
    ch: Channel = Depends(get_channel),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
):
    segs = await media.recordings(ch.media_path)
    if segs is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Media server unreachable")
    out = []
    for seg in segs:
        q = urlencode({"path": ch.media_path, "start": seg["start"], "duration": seg["duration"], "format": "mp4"})
        out.append(Recording(start=seg["start"], duration=seg["duration"], url=f"{s.public_playback_url}/get?{q}"))
    return out
