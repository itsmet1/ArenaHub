from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Channel,
    MatchStatus,
    Player,
    Role,
    Team,
    TeamStatus,
    Tournament,
    TournamentFollow,
    TournamentFormat,
    TournamentStatus,
    User,
)
from ..schemas import (
    AuditOut,
    GenerateFixturesIn,
    MatchOut,
    StandingsOut,
    StatsOut,
    StatusUpdate,
    TeamIn,
    TeamRegistration,
    TeamOut,
    TournamentIn,
    TournamentOut,
    TournamentUpdate,
)
from ..security import get_current_user, get_optional_user, require_roles
from ..services.audit import audit, changed
from ..services.audit_query import MAX_PAGE, audit_page
from ..services.fixtures import generate_fixtures
from ..services.groups import is_groups, settings_problem
from ..services.moderation import can_view, is_hidden
from ..services.notifications import approved_teams, notify, notify_audience
from ..services.standings import compute_standings
from ..services.sports import is_cricket
from ..services.stats import compute_stats
from ..services.team_members import build_players
from .common import get_tournament_or_404, is_owner, require_owner, tournament_out, tournament_outs

router = APIRouter(prefix="/tournaments", tags=["tournaments"])

# Which status changes an organizer may make by hand.
# in_progress and completed are set automatically (fixtures / final result).
ALLOWED_STATUS_CHANGES = {
    TournamentStatus.draft: {TournamentStatus.registration_open},
    TournamentStatus.registration_open: {TournamentStatus.registration_closed},
    TournamentStatus.registration_closed: {TournamentStatus.registration_open},
}


@router.get("", response_model=list[TournamentOut])
def list_tournaments(
    status: TournamentStatus | None = None,
    category: str | None = None,
    mine: bool = False,
    following: bool = False,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    query = select(Tournament).order_by(Tournament.created_at.desc())
    if following:
        if user is None:
            raise HTTPException(401, "Sign in to see the tournaments you follow")
        query = query.join(TournamentFollow).where(TournamentFollow.user_id == user.id)
    if status:
        query = query.where(Tournament.status == status)
    if category:
        query = query.where(Tournament.category == category)
    if mine and user:
        query = query.where(Tournament.organizer_id == user.id)
    tournaments = db.scalars(query).all()
    # Drafts and hidden tournaments are only visible to their organizer (and admins)
    visible = [t for t in tournaments if can_view(user, t)]
    return tournament_outs(db, user, visible)


@router.post("", response_model=TournamentOut, status_code=201)
def create_tournament(
    data: TournamentIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.organizer)),
):
    t = Tournament(**data.model_dump(), organizer_id=user.id)
    db.add(t)
    db.flush()
    audit(db, user, "tournament.created", f"Created {t.name}", entity="tournament", entity_id=t.id,
          tournament=t, after=data.model_dump())
    db.commit()
    return tournament_out(db, user, t)


@router.get("/{tournament_id}", response_model=TournamentOut)
def get_tournament(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    return tournament_out(db, user, t)


@router.patch("/{tournament_id}", response_model=TournamentOut)
def update_tournament(
    tournament_id: int,
    data: TournamentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    changes = data.model_dump(exclude_unset=True)
    if "max_teams" in changes and changes["max_teams"] != t.max_teams:
        if t.status in (TournamentStatus.in_progress, TournamentStatus.completed):
            raise HTTPException(400, "The team limit can't change after fixtures are generated")
        approved = sum(1 for team in t.teams if team.status == TeamStatus.approved)
        if changes["max_teams"] < approved:
            raise HTTPException(400, f"{approved} teams are already approved; the limit can't be lower")
    if "overs_per_innings" in changes and changes["overs_per_innings"] != t.overs_per_innings:
        if not is_cricket(t.sport):
            raise HTTPException(400, "Overs per innings only applies to cricket")
        if any(m.status != MatchStatus.scheduled and not m.is_bye for m in t.matches):
            raise HTTPException(400, "Overs per innings can't change once a match has been played")
    group_fields = {"group_count", "advance_per_group"} & changes.keys()
    if any(changes[f] != getattr(t, f) for f in group_fields):
        if not is_groups(t):
            raise HTTPException(400, "Groups and teams going through only apply to the groups format")
        if t.matches:
            raise HTTPException(400, "The groups are drawn; reset the fixtures to change them")
    if is_groups(t) and (group_fields or "max_teams" in changes):
        problem = settings_problem(
            changes.get("group_count", t.group_count),
            changes.get("advance_per_group", t.advance_per_group),
            changes.get("max_teams", t.max_teams),
        )
        if problem:
            raise HTTPException(400, problem)
    before, after = changed(t, changes)
    if after:
        audit(db, user, "tournament.updated", f"Changed {', '.join(after)} of {t.name}",
              entity="tournament", entity_id=t.id, tournament=t, before=before, after=after)
    for field, value in changes.items():
        setattr(t, field, value)
    db.commit()
    return tournament_out(db, user, t)


@router.patch("/{tournament_id}/status", response_model=TournamentOut)
def change_status(
    tournament_id: int,
    data: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    if data.status not in ALLOWED_STATUS_CHANGES.get(t.status, set()):
        raise HTTPException(400, f"Can't change status from {t.status.value} to {data.status.value}")
    audit(db, user, "tournament.status_changed",
          f"{t.name}: {t.status.value.replace('_', ' ')} → {data.status.value.replace('_', ' ')}",
          entity="tournament", entity_id=t.id, tournament=t,
          before={"status": t.status}, after={"status": data.status})
    t.status = data.status
    db.commit()
    return tournament_out(db, user, t)


# ---------- Following ----------
def get_followable(db: Session, user: User, tournament_id: int) -> Tournament:
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    if t.status == TournamentStatus.draft:
        raise HTTPException(400, "Open the tournament before following it")
    if is_hidden(t):
        raise HTTPException(400, "A hidden tournament can't be followed")
    return t


@router.put("/{tournament_id}/follow", response_model=TournamentOut)
def follow(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Follow a tournament. Following it again changes nothing."""
    t = get_followable(db, user, tournament_id)
    if db.get(TournamentFollow, (user.id, t.id)) is None:
        db.add(TournamentFollow(user_id=user.id, tournament_id=t.id))
        try:
            db.commit()
        except IntegrityError:  # a second click won the race; the follow exists either way
            db.rollback()
    return tournament_out(db, user, t)


@router.delete("/{tournament_id}/follow", response_model=TournamentOut)
def unfollow(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Stop following. Works however the tournament has moved on, and when not following."""
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    row = db.get(TournamentFollow, (user.id, t.id))
    if row is not None:
        db.delete(row)
        db.commit()
    return tournament_out(db, user, t)


@router.delete("/{tournament_id}", status_code=204)
def delete_tournament(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    if t.status != TournamentStatus.draft:
        raise HTTPException(400, "Only draft tournaments can be deleted")
    # No tournament link: the tournament is gone, the entry stays (with its name in the summary).
    audit(db, user, "tournament.deleted", f"Deleted the draft {t.name}", entity="tournament", entity_id=t.id,
          before={"name": t.name, "sport": t.sport, "format": t.format})
    db.delete(t)
    db.commit()


# ---------- Teams in a tournament ----------
@router.get("/{tournament_id}/teams", response_model=list[TeamOut])
def list_teams(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    if is_owner(user, t):
        return sorted(t.teams, key=lambda team: team.created_at)
    # Everyone else sees approved teams, plus their own team if they're its captain
    return [
        team
        for team in sorted(t.teams, key=lambda team: team.created_at)
        if team.status == TeamStatus.approved or (user and team.captain_id == user.id)
    ]


def validate_squad(t: Tournament, data: TeamIn) -> None:
    if not (t.min_squad <= len(data.players) <= t.max_squad):
        raise HTTPException(400, f"Squad must have {t.min_squad} to {t.max_squad} players")


@router.post("/{tournament_id}/teams", response_model=TeamOut, status_code=201)
def register_team(
    tournament_id: int,
    data: TeamRegistration,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.captain)),
):
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    if t.status != TournamentStatus.registration_open:
        raise HTTPException(400, "Registration is not open for this tournament")
    active = [team for team in t.teams if team.status != TeamStatus.rejected]
    if any(team.captain_id == user.id for team in active):
        raise HTTPException(409, "You already registered a team in this tournament")
    if len(active) >= t.max_teams:
        raise HTTPException(400, "This tournament is full")

    if data.team_id is not None:
        source = db.get(Team, data.team_id)
        if source is None or source.tournament_id is not None:
            raise HTTPException(404, "Reusable team not found")
        if source.captain_id != user.id:
            raise HTTPException(403, "You can only register one of your own teams")
        name = source.name
        if any(team.name.lower() == name.lower() for team in active):
            raise HTTPException(409, "A team with this name is already registered")
        accepted_players = [p for p in source.players if p.member_status == "accepted"]
        if not (t.min_squad <= len(accepted_players) <= t.max_squad):
            raise HTTPException(400, f"Squad must have {t.min_squad} to {t.max_squad} players")
        team = Team(
            tournament_id=t.id,
            source_team_id=source.id,
            name=name,
            captain_id=user.id,
            status=TeamStatus.pending,
        )
        team.players = [
            Player(
                user_id=p.user_id,
                name=p.name,
                jersey_number=p.jersey_number,
                position=p.position,
                member_status="accepted",
            )
            for p in accepted_players
        ]
    else:
        inline = TeamIn(name=data.name, players=data.players or [])
        if any(team.name.lower() == inline.name.strip().lower() for team in active):
            raise HTTPException(409, "A team with this name is already registered")
        validate_squad(t, inline)
        team = Team(tournament_id=t.id, name=inline.name.strip(), captain_id=user.id)
        team.players = build_players(db, inline.players)
    db.add(team)
    notify(
        db,
        t.organizer_id,
        "team_registered",
        f"{team.name} registered for {t.name} and is waiting for approval.",
        f"/tournaments/{t.id}",
    )
    db.commit()
    return team


# ---------- Fixtures ----------
@router.post("/{tournament_id}/fixtures", response_model=list[MatchOut], status_code=201)
def create_fixtures(
    tournament_id: int,
    data: GenerateFixturesIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    if t.status != TournamentStatus.registration_closed:
        raise HTTPException(400, "Close registration before generating fixtures")
    if t.matches:
        raise HTTPException(409, "Fixtures already exist; reset them first")

    teams = sorted(approved_teams(t.teams), key=lambda team: team.created_at)
    matches = generate_fixtures(db, t, teams, data.shuffle, data.double_round_robin)
    t.status = TournamentStatus.in_progress
    audit(db, user, "fixtures.generated", f"Generated {len(matches)} fixtures for {t.name}",
          entity="tournament", entity_id=t.id, tournament=t,
          after={"matches": len(matches), "teams": len(teams), "shuffle": data.shuffle,
                 "double_round_robin": data.double_round_robin})
    notify_audience(
        db, t, teams, "fixture_published", f"Fixtures for {t.name} are published.", f"/tournaments/{t.id}"
    )
    db.commit()
    return sorted(matches, key=lambda m: (m.round, m.position))


@router.delete("/{tournament_id}/fixtures", status_code=204)
def reset_fixtures(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    # Any match that has started (live, finished or with a result) keeps the fixtures in place.
    if any(m.status != MatchStatus.scheduled and not m.is_bye for m in t.matches):
        raise HTTPException(400, "Matches have started or have results; fixtures can't be reset")
    audit(db, user, "fixtures.reset", f"Reset the fixtures of {t.name}", entity="tournament", entity_id=t.id,
          tournament=t, before={"matches": len(t.matches)})
    for m in list(t.matches):
        m.next_match_id = None
    # Streams showing these fixtures keep running, just without the link.
    match_ids = [m.id for m in t.matches]
    for ch in db.scalars(select(Channel).where(Channel.match_id.in_(match_ids))):
        ch.match_id = None
    db.flush()
    t.matches.clear()
    for team in t.teams:
        team.group_label = None  # the next draw deals the groups again
    t.champion_team_id = None
    t.status = TournamentStatus.registration_closed
    db.commit()


@router.get("/{tournament_id}/matches", response_model=list[MatchOut])
def list_matches(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    return sorted(t.matches, key=lambda m: (m.round, m.position))


@router.get("/{tournament_id}/stats", response_model=StatsOut)
def stats(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """Top scorers and cards, from the events scorers record live."""
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    return compute_stats(db, t)


@router.get("/{tournament_id}/standings", response_model=StandingsOut)
def standings(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if not can_view(user, t):
        raise HTTPException(404, "Tournament not found")
    if t.format == TournamentFormat.knockout:
        raise HTTPException(400, "A knockout has no table; see the bracket")
    return compute_standings(t)


@router.get("/{tournament_id}/audit-log", response_model=list[AuditOut])
def tournament_audit_log(
    tournament_id: int,
    before_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The tournament's history for its organizer (and admins), newest first."""
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t)
    return audit_page(db, tournament_id=t.id, before_id=before_id, limit=limit)
