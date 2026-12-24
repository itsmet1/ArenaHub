"""Auth hook called by MediaMTX (authMethod: http) for every publish / read / playback.

2xx = allowed, anything else = refused. Only `live/<slug>` paths of existing channels
exist; publishing additionally needs the channel's stream key, supplied as:
  * RTMP  : stream key "<slug>?key=<stream_key>"           -> query "key=..."
  * WHIP  : HTTP Basic publisher:<stream_key> (or Bearer)   -> password / token
  * SRT   : streamid publish:live/<slug>:publisher:<key>    -> password
"""

import secrets
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Channel, utcnow
from ..schemas import MediaAuthRequest

router = APIRouter(prefix="/media", tags=["media"])

ALLOW = Response(status_code=status.HTTP_204_NO_CONTENT)


def deny() -> Response:
    return Response(status_code=status.HTTP_401_UNAUTHORIZED)


def presented_key(req: MediaAuthRequest) -> str:
    query_key = (parse_qs(req.query).get("key") or [""])[0]
    return query_key or req.password or req.token


@router.post("/auth", include_in_schema=False)
def media_auth(req: MediaAuthRequest, db: Session = Depends(get_db)):
    if not req.path.startswith("live/"):
        return deny()
    slug = req.path[len("live/"):]
    ch = db.scalar(select(Channel).where(Channel.slug == slug))
    if ch is None:
        return deny()

    if req.action in ("read", "playback"):
        return ALLOW  # public viewing

    if req.action == "publish":
        if ch.stopped_at is not None:
            return deny()  # stopped from the studio or on confirming the match's result
        key = presented_key(req)
        if key and secrets.compare_digest(key.encode(), ch.stream_key.encode()):
            ch.last_live_at = utcnow()
            db.commit()
            return ALLOW
        return deny()

    return deny()  # api / metrics / pprof are never granted through the hook
