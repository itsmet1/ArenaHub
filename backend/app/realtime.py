"""Real-time "something changed" signals over WebSockets.

Clients open one socket (/api/v1/ws) and subscribe to topics:

    user:<id>          their own notifications (after an "auth" message with their access token)
    tournament:<id>    teams, fixtures, results, standings (drafts: organizer/admin only)
    match:<id>         one match's live score, clock and timeline (same visibility as its tournament)
    channel:<slug>     a stream's overlay and live status
    channels           any stream going live/offline or changing (the live hub)

Events carry no private data, only {"topic", "type"}; the page reloads what it shows through the
normal REST API, so permission checks stay in one place.

Changes are detected centrally: SQLAlchemy session hooks note which tournaments/channels/users a
commit touched and publish after the commit succeeds. A changed match also signals every stream
linked to it, so overlays follow the live score. The hub lives in this process, which suits the
single API server; with several servers, fan events out through Redis pub/sub instead.
"""
import asyncio
import logging
from collections import defaultdict

from fastapi import WebSocket
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from .models import Channel, Match, MatchEvent, Notification, Player, Team, Tournament

log = logging.getLogger("arenahub.realtime")


class Hub:
    def __init__(self) -> None:
        self._subs: dict[str, set[WebSocket]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self) -> None:
        """Remember the server's event loop so worker threads (sync endpoints) can publish."""
        self._loop = asyncio.get_running_loop()

    def subscribe(self, topic: str, ws: WebSocket) -> None:
        self._subs[topic].add(ws)

    def unsubscribe(self, topic: str, ws: WebSocket) -> None:
        subs = self._subs.get(topic)
        if subs is not None:
            subs.discard(ws)
            if not subs:
                del self._subs[topic]

    def drop(self, ws: WebSocket) -> None:
        for topic in list(self._subs):
            self.unsubscribe(topic, ws)

    def topics_of(self, ws: WebSocket) -> list[str]:
        return [t for t, subs in self._subs.items() if ws in subs]

    def subscriber_count(self, topic: str) -> int:
        return len(self._subs.get(topic, ()))

    def has_channel_subscribers(self) -> bool:
        return any(t == "channels" or t.startswith("channel:") for t in self._subs)

    async def publish(self, topic: str, kind: str = "changed") -> None:
        for ws in list(self._subs.get(topic, ())):
            try:
                await ws.send_json({"topic": topic, "type": kind})
            except Exception:  # closed socket; its handler cleans up
                self.drop(ws)

    def publish_threadsafe(self, topic: str, kind: str = "changed") -> None:
        """Publish from any thread (sync endpoints run in a thread pool)."""
        loop = self._loop
        if loop is None or loop.is_closed() or not self._subs.get(topic):
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            loop.create_task(self.publish(topic, kind))
        else:
            asyncio.run_coroutine_threadsafe(self.publish(topic, kind), loop)


hub = Hub()


# ---------- detect what a commit changed ----------
def _note(session: Session, topic: str) -> None:
    session.info.setdefault("realtime_topics", set()).add(topic)


def _topics_for(session: Session, obj: object, matches: set[int]) -> None:
    if isinstance(obj, Tournament) and obj.id is not None:
        _note(session, f"tournament:{obj.id}")
    elif isinstance(obj, Match) and obj.tournament_id is not None:
        _note(session, f"tournament:{obj.tournament_id}")
        if obj.id is not None:
            _note(session, f"match:{obj.id}")
            matches.add(obj.id)
    elif isinstance(obj, MatchEvent) and obj.match_id is not None:
        _note(session, f"match:{obj.match_id}")
        matches.add(obj.match_id)
    elif isinstance(obj, Team) and obj.tournament_id is not None:
        _note(session, f"tournament:{obj.tournament_id}")
    elif isinstance(obj, Player):
        team = obj.__dict__.get("team")  # only if already loaded: no lazy loads during a flush
        if team is not None and team.tournament_id is not None:
            _note(session, f"tournament:{team.tournament_id}")
    elif isinstance(obj, Notification):
        _note(session, f"user:{obj.user_id}")
    elif isinstance(obj, Channel):
        _note(session, f"channel:{obj.slug}")
        _note(session, "channels")


@event.listens_for(Session, "after_flush")
def _collect(session: Session, flush_context) -> None:
    matches: set[int] = set()
    for obj in (*session.new, *session.dirty, *session.deleted):
        _topics_for(session, obj, matches)
    if matches:
        # Streams showing these matches redraw their overlay. Runs inside the flush's transaction.
        slugs = session.connection().scalars(select(Channel.slug).where(Channel.match_id.in_(matches))).all()
        for slug in slugs:
            _note(session, f"channel:{slug}")
        if slugs:
            _note(session, "channels")


@event.listens_for(Session, "after_commit")
def _publish(session: Session) -> None:
    for topic in session.info.pop("realtime_topics", ()):
        hub.publish_threadsafe(topic)


@event.listens_for(Session, "after_rollback")
def _discard(session: Session) -> None:
    session.info.pop("realtime_topics", None)
