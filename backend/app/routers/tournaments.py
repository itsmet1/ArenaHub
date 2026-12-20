from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    MatchStatus,
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Player,
    Role,
    Team,
    TeamStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
    User,
)
from ..schemas import (
    GenerateFixturesIn,
    MatchOut,
    ScorerOption,
    StandingsOut,
    StatusUpdate,
    TeamIn,
    TeamRegistration,
    TeamOut,
    TournamentIn,
    TournamentOut,
    TournamentUpdate,
)
from ..security import get_current_user, get_optional_user, require_roles
from ..services.fixtures import generate_fixtures
from ..services.notifications import (
    approved_teams,
    notify,
    notify_team_captains,
    notify_tournament_registration_managers,
)
from ..services.standings import compute_standings
from ..services.team_members import build_players
from .common import (
    TournamentCapability,
    get_tournament_or_404,
    has_tournament_permission,
    is_owner,
    require_owner,
    require_tournament_permission,
    tournament_out,
)
from .organization_common import has_active_organization_role, is_organization_owner

router = APIRouter(prefix="/tournaments", tags=["tournaments"])

# Which status changes an organizer may make by hand.
# in_progress and completed are set automatically (fixtures / final result).
ALLOWED_STATUS_CHANGES = {
    TournamentStatus.draft: {TournamentStatus.registration_open},
    TournamentStatus.registration_open: {TournamentStatus.registration_closed},
    TournamentStatus.registration_closed: {TournamentStatus.registration_open},
}


def organization_owner_filter(user_id: int):
    return select(Organization.id).where(
        Organization.id == Tournament.owner_organization_id,
        Organization.owner_user_id == user_id,
        Organization.status == OrganizationStatus.active,
    ).exists()


def active_organization_admin_filter(user_id: int):
    return (
        select(OrganizationMember.id)
        .join(Organization)
        .where(
            OrganizationMember.organization_id == Tournament.owner_organization_id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.role == OrganizationMemberRole.admin,
            OrganizationMember.status == OrganizationMemberStatus.active,
            Organization.status == OrganizationStatus.active,
        )
        .exists()
    )


@router.get("", response_model=list[TournamentOut])
def list_tournaments(
    status: TournamentStatus | None = None,
    category: str | None = None,
    mine: bool = False,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    query = (
        select(Tournament)
        .options(
            selectinload(Tournament.organizer),
            selectinload(Tournament.owner_user),
            selectinload(Tournament.owner_organization),
            selectinload(Tournament.teams),
        )
        .order_by(Tournament.created_at.desc())
    )
    if status:
        query = query.where(Tournament.status == status)
    if category:
        query = query.where(Tournament.category == category)
    if mine:
        if user is None:
            raise HTTPException(401, "Log in to see your tournaments")
        query = query.where(
            or_(
                Tournament.owner_user_id == user.id,
                organization_owner_filter(user.id),
            )
        )
    if user is None:
        query = query.where(Tournament.status != TournamentStatus.draft)
    elif user.role != Role.admin:
        query = query.where(
            or_(
                Tournament.status != TournamentStatus.draft,
                Tournament.owner_user_id == user.id,
                organization_owner_filter(user.id),
                active_organization_admin_filter(user.id),
            )
        )
    return [tournament_out(t) for t in db.scalars(query).all()]


@router.post("", response_model=TournamentOut, status_code=201)
def create_tournament(
    data: TournamentIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if data.owner_organization_id is None:
        if user.role not in (Role.organizer, Role.admin):
            raise HTTPException(403, "Your role can't do this")
        owner_user_id = user.id
        owner_organization_id = None
    else:
        organization = db.get(Organization, data.owner_organization_id)
        if (
            organization is None
            or organization.status != OrganizationStatus.active
            or not (
                is_organization_owner(user, organization)
                or has_active_organization_role(
                    db,
                    user,
                    organization,
                    (OrganizationMemberRole.admin,),
                )
            )
        ):
            raise HTTPException(404, "Organization not found")
        owner_user_id = None
        owner_organization_id = organization.id

    fields = data.model_dump(exclude={"owner_organization_id"})
    t = Tournament(
        **fields,
        organizer_id=user.id,
        owner_user_id=owner_user_id,
        owner_organization_id=owner_organization_id,
    )
    db.add(t)
    db.commit()
    return tournament_out(t)


@router.get("/{tournament_id}", response_model=TournamentOut)
def get_tournament(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if t.status == TournamentStatus.draft and not is_owner(user, t):
        raise HTTPException(404, "Tournament not found")
    return tournament_out(t)


@router.patch("/{tournament_id}", response_model=TournamentOut)
def update_tournament(
    tournament_id: int,
    data: TournamentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.manage_settings,
    )
    changes = data.model_dump(exclude_unset=True)
    if "max_teams" in changes and changes["max_teams"] != t.max_teams:
        if t.status in (TournamentStatus.in_progress, TournamentStatus.completed):
            raise HTTPException(400, "The team limit can't change after fixtures are generated")
        approved = sum(1 for team in t.teams if team.status == TeamStatus.approved)
        if changes["max_teams"] < approved:
            raise HTTPException(400, f"{approved} teams are already approved; the limit can't be lower")
    for field, value in changes.items():
        setattr(t, field, value)
    db.commit()
    return tournament_out(t)


@router.patch("/{tournament_id}/status", response_model=TournamentOut)
def change_status(
    tournament_id: int,
    data: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.manage_settings,
    )
    if data.status not in ALLOWED_STATUS_CHANGES.get(t.status, set()):
        raise HTTPException(400, f"Can't change status from {t.status.value} to {data.status.value}")
    t.status = data.status
    db.commit()
    return tournament_out(t)


@router.delete("/{tournament_id}", status_code=204)
def delete_tournament(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_owner(user, t, db)
    if t.status != TournamentStatus.draft:
        raise HTTPException(400, "Only draft tournaments can be deleted")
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
    if t.status == TournamentStatus.draft and not is_owner(user, t):
        raise HTTPException(404, "Tournament not found")
    if has_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.view_management,
    ):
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
    notify_tournament_registration_managers(
        db,
        t,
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
    require_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.manage_fixtures,
    )
    if t.status != TournamentStatus.registration_closed:
        raise HTTPException(400, "Close registration before generating fixtures")
    if t.matches:
        raise HTTPException(409, "Fixtures already exist; reset them first")

    teams = sorted(approved_teams(t.teams), key=lambda team: team.created_at)
    matches = generate_fixtures(db, t, teams, data.shuffle, data.double_round_robin)
    t.status = TournamentStatus.in_progress
    notify_team_captains(
        db, teams, "fixture_published", f"Fixtures for {t.name} are published.", f"/tournaments/{t.id}"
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
    require_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.manage_fixtures,
    )
    if any(m.status == MatchStatus.completed and not m.is_bye for m in t.matches):
        raise HTTPException(400, "Results have been entered; fixtures can't be reset")
    for m in list(t.matches):
        m.next_match_id = None
    db.flush()
    t.matches.clear()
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
    if t.status == TournamentStatus.draft and not is_owner(user, t):
        raise HTTPException(404, "Tournament not found")
    return sorted(t.matches, key=lambda m: (m.round, m.position))


@router.get("/{tournament_id}/scorers", response_model=list[ScorerOption])
def list_tournament_scorers(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = get_tournament_or_404(db, tournament_id)
    require_tournament_permission(
        db,
        user,
        t,
        TournamentCapability.manage_fixtures,
    )
    return db.scalars(
        select(User)
        .where(User.role == Role.scorer, User.is_active.is_(True))
        .order_by(User.name, User.id)
    ).all()


@router.get("/{tournament_id}/standings", response_model=StandingsOut)
def standings(
    tournament_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    t = get_tournament_or_404(db, tournament_id)
    if t.status == TournamentStatus.draft and not is_owner(user, t):
        raise HTTPException(404, "Tournament not found")
    if t.format != TournamentFormat.league:
        raise HTTPException(400, "Standings are only for league tournaments; see the bracket")
    return compute_standings(t)
