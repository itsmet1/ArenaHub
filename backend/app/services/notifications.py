"""Creating notifications for the right people.

Tournament-wide news (fixtures, a match going live, results, kick-off changes, the knockout draw,
the champion) goes to the teams' captains and to everyone following the tournament. Each person
is told once per event: a captain who also follows gets the captain's copy only.
"""
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Notification, Team, TeamStatus, Tournament, TournamentFollow, TournamentStatus


def notify(db: Session, user_id: int, type_: str, message: str, link: str | None = None):
    db.add(Notification(user_id=user_id, type=type_, message=message, link=link))


def notify_team_captains(
    db: Session, teams: Iterable[Team | None], type_: str, message: str, link: str | None = None,
    skip: Iterable[int] = (),
) -> set[int]:
    """Tell each team's captain once; returns who was told (plus `skip`)."""
    seen: set[int] = set(skip)
    for team in teams:
        if team is None or (team.tournament is not None and team.tournament.hidden_at is not None):
            continue  # a hidden tournament sends nobody its news
        if team.captain_id not in seen:
            seen.add(team.captain_id)
            notify(db, team.captain_id, type_, message, link)
    return seen


def follower_ids(db: Session, tournament: Tournament) -> list[int]:
    return list(db.scalars(
        select(TournamentFollow.user_id)
        .where(TournamentFollow.tournament_id == tournament.id)
        .order_by(TournamentFollow.created_at, TournamentFollow.user_id)
    ))


def notify_followers(
    db: Session, tournament: Tournament, type_: str, message: str, link: str | None = None,
    skip: Iterable[int] = (),
) -> set[int]:
    """Tell everyone following the tournament, except those in `skip`; returns everyone told."""
    seen: set[int] = set(skip)
    if tournament.hidden_at is not None:
        return seen
    for user_id in follower_ids(db, tournament):
        if user_id not in seen:
            seen.add(user_id)
            notify(db, user_id, type_, message, link)
    return seen


def notify_audience(
    db: Session, tournament: Tournament, teams: Iterable[Team | None], type_: str, message: str,
    link: str | None = None,
) -> set[int]:
    """The same news for the teams' captains and the tournament's followers, once each."""
    told = notify_team_captains(db, teams, type_, message, link)
    return notify_followers(db, tournament, type_, message, link, skip=told)


def current_champion(tournament: Tournament) -> int | None:
    """The champion's team id once the tournament is over, else None."""
    return tournament.champion_team_id if tournament.status == TournamentStatus.completed else None


def announce_champion(db: Session, tournament: Tournament, before: int | None) -> None:
    """After a result: if it crowned a champion, or a correction changed who, say so.

    `before` is current_champion(tournament) from before the result was recorded.
    """
    now = current_champion(tournament)
    champion = db.get(Team, now) if now is not None and now != before else None
    if champion is None:
        return
    message = (f"After a corrected result, {champion.name} are now the champions of {tournament.name}!"
               if before is not None else f"{champion.name} are the champions of {tournament.name}!")
    notify_audience(db, tournament, approved_teams(tournament.teams), "champion", message,
                    f"/tournaments/{tournament.id}")


def approved_teams(teams: list[Team]) -> list[Team]:
    return [t for t in teams if t.status == TeamStatus.approved]
