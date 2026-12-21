"""WebSocket endpoint for real-time signals (see app/realtime.py for the topics)."""
import jwt
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Channel, Match, Role, Tournament, TournamentStatus, User
from ..realtime import hub

router = APIRouter(tags=["realtime"])


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    s = get_settings()
    try:
        user_id = int(jwt.decode(token, s.secret_key, algorithms=[s.algorithm])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    user = db.get(User, user_id)
    return user if user is not None and user.is_active else None


def may_subscribe(db: Session, topic: str, user: User | None) -> bool:
    kind, _, key = topic.partition(":")
    try:
        if topic == "channels":
            return True
        if kind == "user":
            return user is not None and str(user.id) == key
        if kind == "channel":
            return db.scalar(select(Channel.id).where(Channel.slug == key)) is not None
        if kind in ("tournament", "match"):
            if kind == "match":
                m = db.get(Match, int(key))
                t = m.tournament if m is not None else None
            else:
                t = db.get(Tournament, int(key))
            if t is None:
                return False
            if t.status != TournamentStatus.draft:
                return True
            return user is not None and (user.role == Role.admin or user.id == t.organizer_id)
    except ValueError:
        return False
    finally:
        db.close()  # release the connection between checks; the socket may stay open for hours
    return False


@router.websocket("/ws")
async def realtime(ws: WebSocket, db: Session = Depends(get_db)):
    """Client → {"action": "auth", "token": …}, {"action": "subscribe"|"unsubscribe", "topic": …}, {"action": "ping"}.
    Server → {"topic", "type": "changed"|"status"}, {"type": "authed"|"subscribed"|"error"|"pong", …}.

    The access token travels in a message, not the URL, so it never lands in access logs.
    Sending "auth" again (signed in/out) drops `user:` topics that no longer belong to the socket.
    """
    await ws.accept()
    hub.bind_loop()
    await run_in_threadpool(db.close)
    user: User | None = None
    try:
        while True:
            msg = await ws.receive_json()
            if not isinstance(msg, dict):
                continue
            action, topic = msg.get("action"), str(msg.get("topic", ""))[:100]
            if action == "ping":
                await ws.send_json({"type": "pong"})
            elif action == "auth":
                user = await run_in_threadpool(_authenticate, db, msg.get("token"))
                for t in hub.topics_of(ws):
                    if t.startswith("user:") and (user is None or t != f"user:{user.id}"):
                        hub.unsubscribe(t, ws)
                await ws.send_json({"type": "authed", "signed_in": user is not None})
            elif action == "subscribe":
                if await run_in_threadpool(may_subscribe, db, topic, user):
                    hub.subscribe(topic, ws)
                    await ws.send_json({"type": "subscribed", "topic": topic})
                else:
                    await ws.send_json({"type": "error", "topic": topic, "detail": "Not allowed"})
            elif action == "unsubscribe":
                hub.unsubscribe(topic, ws)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass  # client went away or sent something that isn't JSON
    finally:
        hub.drop(ws)


def _authenticate(db: Session, token: object) -> User | None:
    try:
        return user_from_token(db, token if isinstance(token, str) else None)
    finally:
        db.close()
