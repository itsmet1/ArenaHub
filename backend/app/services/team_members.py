from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fastapi import HTTPException

from ..models import Player, User
from ..schemas import PlayerIn


def build_players(db: Session, entries: list[PlayerIn]) -> list[Player]:
    players: list[Player] = []
    seen_user_ids: set[int] = set()

    for entry in entries:
        if entry.username:
            username = entry.username.strip()
            user = db.scalar(
                select(User).where(
                    User.is_active.is_(True),
                    func.lower(User.username) == username.lower(),
                )
            )
            if user is None:
                raise HTTPException(404, f"Username '{username}' was not found")
            if user.id in seen_user_ids:
                raise HTTPException(409, f"Username '{username}' was added more than once")
            seen_user_ids.add(user.id)
            players.append(
                Player(
                    user_id=user.id,
                    name=user.name,
                    jersey_number=entry.jersey_number,
                    position=entry.position,
                    member_status="pending",
                )
            )
        else:
            players.append(
                Player(
                    name=entry.name.strip(),
                    jersey_number=entry.jersey_number,
                    position=entry.position,
                    member_status="accepted",
                )
            )

    return players
