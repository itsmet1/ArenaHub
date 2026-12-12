from typing import List, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..database import get_db
from ..services.media import LiveStatus, MediaClient, get_media
from ..models import Channel, Role, User, new_stream_key, slugify, utcnow
from ..schemas import (
    ChannelCreate,
    ChannelCreated,
    ChannelList,
    ChannelOut,
    ChannelUpdate,
    IngestOut,
    LiveOut,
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


def to_out(ch: Channel, st: LiveStatus, s: Settings, user: Optional[User] = None) -> ChannelOut:
    return ChannelOut(
        slug=ch.slug,
        owner=UserBrief.model_validate(ch.owner),
        can_manage=can_manage(user, ch),
        title=ch.title,
        sport=ch.sport,  # type: ignore[arg-type]
        description=ch.description,
        record=ch.record,
        created_at=ch.created_at,
        last_live_at=ch.last_live_at,
        scoreboard=Scoreboard(
            visible=ch.scoreboard_visible,
            home_team=ch.home_team,
            away_team=ch.away_team,
            home_score=ch.home_score,
            away_score=ch.away_score,
            clock=ch.clock_label,
        ),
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


def ingest_for(ch: Channel, s: Settings) -> IngestOut:
    return IngestOut(
        stream_key=ch.stream_key,
        rtmp_server=s.public_rtmp_url,
        rtmp_stream_key=f"{ch.slug}?key={ch.stream_key}",
        srt_url=f"{s.public_srt_host}?streamid=publish:{ch.media_path}:{WHIP_USER}:{ch.stream_key}",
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
    db: Session = Depends(get_db),
    media: MediaClient = Depends(get_media),
    s: Settings = Depends(get_settings),
    user: User = Depends(require_roles(Role.organizer, Role.scorer)),
):
    ch = Channel(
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
    return ChannelCreated(channel=to_out(ch, st, s, user), ingest=ingest_for(ch, s))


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
def read_ingest(ch: Channel = Depends(owned_channel), s: Settings = Depends(get_settings)):
    return ingest_for(ch, s)


@router.post("/{slug}/rotate-key", response_model=IngestOut)
def rotate_key(
    ch: Channel = Depends(owned_channel),
    db: Session = Depends(get_db),
    s: Settings = Depends(get_settings),
):
    """New stream key. Encoders using the old key are refused on their next connect."""
    ch.stream_key = new_stream_key()
    ch.updated_at = utcnow()
    db.commit()
    return ingest_for(ch, s)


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
