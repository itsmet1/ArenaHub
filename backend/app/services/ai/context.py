import json

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from ...models import (
    Match,
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
    OrganizationStatus,
    Role,
    Team,
    TeamStatus,
    Tournament,
    TournamentStatus,
    User,
)
from ...routers.common import TournamentCapability, has_tournament_permission
from ...routers.organization_common import can_access_organization, is_organization_owner
from .contracts import (
    AIContextBundle,
    AIContextCategory,
    AIContextSelection,
    AssignedMatchContext,
    OrganizationProfileContext,
    RegistrationContext,
    TournamentContext,
)

MAX_CONTEXT_RECORDS_PER_CATEGORY = 4
MAX_CONTEXT_BYTES = 8 * 1024


class AIContextAccessError(Exception):
    """An explicitly requested resource was missing or outside the caller's access."""


class AIContextSizeLimitError(Exception):
    """The authorized context projection exceeded its serialized size limit."""


def _approved_count():
    return (
        select(func.count(Team.id))
        .where(
            Team.tournament_id == Tournament.id,
            Team.status == TeamStatus.approved,
        )
        .correlate(Tournament)
        .scalar_subquery()
    )


def _tournament_summary_statement():
    return select(
        Tournament.id,
        Tournament.name,
        Tournament.sport,
        Tournament.format,
        Tournament.status,
        Tournament.start_date,
        Tournament.end_date,
        _approved_count().label("approved_count"),
    )


def _to_tournament_context(row) -> TournamentContext:
    return TournamentContext(
        name=row.name,
        sport=row.sport,
        format=row.format.value,
        status=row.status.value,
        start_date=row.start_date,
        end_date=row.end_date,
        approved_count=row.approved_count,
    )


def _verify_explicit_ids(requested_ids: list[int], result_count: int) -> None:
    if requested_ids and result_count != len(requested_ids):
        raise AIContextAccessError()


def _public_tournaments(
    db: Session,
    requested_ids: list[int],
) -> list[TournamentContext]:
    statement = _tournament_summary_statement().where(
        Tournament.status != TournamentStatus.draft
    )
    if requested_ids:
        statement = statement.where(Tournament.id.in_(requested_ids))
    rows = db.execute(
        statement.order_by(Tournament.created_at.desc(), Tournament.id.desc()).limit(
            MAX_CONTEXT_RECORDS_PER_CATEGORY
        )
    ).all()
    _verify_explicit_ids(requested_ids, len(rows))
    return [_to_tournament_context(row) for row in rows]


def _owned_tournaments(
    db: Session,
    user: User,
    requested_ids: list[int],
) -> list[TournamentContext]:
    active_owned_organization = (
        select(Organization.id)
        .where(
            Organization.id == Tournament.owner_organization_id,
            Organization.owner_user_id == user.id,
            Organization.status == OrganizationStatus.active,
        )
        .exists()
    )
    statement = _tournament_summary_statement().where(
        or_(
            Tournament.owner_user_id == user.id,
            active_owned_organization,
        )
    )
    if requested_ids:
        statement = statement.where(Tournament.id.in_(requested_ids))
    rows = db.execute(
        statement.order_by(Tournament.created_at.desc(), Tournament.id.desc()).limit(
            MAX_CONTEXT_RECORDS_PER_CATEGORY
        )
    ).all()

    projections: list[TournamentContext] = []
    for row in rows:
        tournament = db.get(Tournament, row.id)
        if tournament is not None and has_tournament_permission(
            db,
            user,
            tournament,
            TournamentCapability.manage_settings,
        ):
            projections.append(_to_tournament_context(row))
    _verify_explicit_ids(requested_ids, len(projections))
    return projections


def _management_candidates(db: Session, user: User, requested_ids: list[int]):
    statement = _tournament_summary_statement()
    if user.role != Role.admin:
        active_membership = (
            select(OrganizationMember.id)
            .join(
                Organization,
                Organization.id == OrganizationMember.organization_id,
            )
            .where(
                OrganizationMember.organization_id
                == Tournament.owner_organization_id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == OrganizationMemberStatus.active,
                Organization.status == OrganizationStatus.active,
            )
            .exists()
        )
        active_owned_organization = (
            select(Organization.id)
            .where(
                Organization.id == Tournament.owner_organization_id,
                Organization.owner_user_id == user.id,
                Organization.status == OrganizationStatus.active,
            )
            .exists()
        )
        statement = statement.where(
            or_(
                Tournament.owner_user_id == user.id,
                active_owned_organization,
                active_membership,
            )
        )
    if requested_ids:
        statement = statement.where(Tournament.id.in_(requested_ids))
    return db.execute(
        statement.order_by(Tournament.created_at.desc(), Tournament.id.desc()).limit(
            MAX_CONTEXT_RECORDS_PER_CATEGORY
        )
    ).all()


def _registration_management(
    db: Session,
    user: User,
    requested_ids: list[int],
) -> list[RegistrationContext]:
    authorized_rows: list[tuple[object, bool]] = []
    for row in _management_candidates(db, user, requested_ids):
        tournament = db.get(Tournament, row.id)
        if tournament is None or not has_tournament_permission(
            db,
            user,
            tournament,
            TournamentCapability.view_management,
        ):
            continue
        can_manage = has_tournament_permission(
            db,
            user,
            tournament,
            TournamentCapability.manage_registrations,
        )
        authorized_rows.append((row, can_manage))

    _verify_explicit_ids(requested_ids, len(authorized_rows))
    manageable_ids = [row.id for row, can_manage in authorized_rows if can_manage]
    pending_counts: dict[int, int] = {}
    if manageable_ids:
        pending_counts = {
            tournament_id: count
            for tournament_id, count in db.execute(
                select(Team.tournament_id, func.count(Team.id))
                .where(
                    Team.tournament_id.in_(manageable_ids),
                    Team.status == TeamStatus.pending,
                )
                .group_by(Team.tournament_id)
            ).all()
        }

    return [
        RegistrationContext(
            **_to_tournament_context(row).model_dump(),
            pending_count=pending_counts.get(row.id, 0) if can_manage else None,
        )
        for row, can_manage in authorized_rows
    ]


def _assigned_matches(
    db: Session,
    user: User,
    requested_ids: list[int],
) -> list[AssignedMatchContext]:
    if user.role not in (Role.scorer, Role.admin):
        _verify_explicit_ids(requested_ids, 0)
        return []

    home_team = aliased(Team)
    away_team = aliased(Team)
    statement = (
        select(
            Match.id,
            Tournament.name.label("tournament_name"),
            Match.round,
            Match.round_name,
            home_team.name.label("home_team"),
            away_team.name.label("away_team"),
            Match.scheduled_at,
            Match.status,
            Match.home_score,
            Match.away_score,
        )
        .join(Tournament, Tournament.id == Match.tournament_id)
        .outerjoin(home_team, home_team.id == Match.home_team_id)
        .outerjoin(away_team, away_team.id == Match.away_team_id)
        .where(Match.scorer_id == user.id)
    )
    if requested_ids:
        statement = statement.where(Match.id.in_(requested_ids))
    rows = db.execute(
        statement.order_by(
            Match.status,
            Match.round,
            Match.position,
            Match.id,
        ).limit(MAX_CONTEXT_RECORDS_PER_CATEGORY)
    ).all()
    _verify_explicit_ids(requested_ids, len(rows))
    return [
        AssignedMatchContext(
            tournament_name=row.tournament_name,
            round=row.round,
            round_name=row.round_name,
            home_team=row.home_team,
            away_team=row.away_team,
            scheduled_at=row.scheduled_at,
            status=row.status.value,
            home_score=row.home_score,
            away_score=row.away_score,
        )
        for row in rows
    ]


def _organization_profiles(
    db: Session,
    user: User,
    requested_ids: list[int],
) -> list[OrganizationProfileContext]:
    statement = select(
        Organization.id,
        Organization.name,
        Organization.slug,
        Organization.status,
    )
    if requested_ids:
        statement = statement.where(Organization.id.in_(requested_ids))
    if user.role == Role.admin:
        if not requested_ids:
            return []
    else:
        active_membership = (
            select(OrganizationMember.id)
            .where(
                OrganizationMember.organization_id == Organization.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == OrganizationMemberStatus.active,
            )
            .exists()
        )
        statement = statement.where(
            Organization.status == OrganizationStatus.active,
            or_(
                Organization.owner_user_id == user.id,
                active_membership,
            ),
        )

    rows = db.execute(
        statement.order_by(Organization.name, Organization.id).limit(
            MAX_CONTEXT_RECORDS_PER_CATEGORY
        )
    ).all()
    projections: list[OrganizationProfileContext] = []
    for row in rows:
        organization = db.get(Organization, row.id)
        if organization is None:
            continue
        if user.role != Role.admin and (
            organization.status != OrganizationStatus.active
            or not can_access_organization(db, user, organization)
        ):
            continue

        access_role = None
        if organization.status == OrganizationStatus.active:
            if is_organization_owner(user, organization):
                access_role = "owner"
            else:
                membership_role = db.scalar(
                    select(OrganizationMember.role).where(
                        OrganizationMember.organization_id == organization.id,
                        OrganizationMember.user_id == user.id,
                        OrganizationMember.status == OrganizationMemberStatus.active,
                    )
                )
                if membership_role is not None:
                    access_role = membership_role.value
        projections.append(
            OrganizationProfileContext(
                name=row.name,
                slug=row.slug,
                access_role=access_role,
            )
        )

    _verify_explicit_ids(requested_ids, len(projections))
    return projections


def serialize_ai_context(context: AIContextBundle) -> str:
    serialized = json.dumps(
        context.model_dump(mode="json", exclude_defaults=True),
        ensure_ascii=True,
        separators=(",", ":"),
    )
    if len(serialized.encode("utf-8")) > MAX_CONTEXT_BYTES:
        raise AIContextSizeLimitError()
    return serialized


def build_ai_context(
    db: Session,
    user: User,
    selection: AIContextSelection,
) -> AIContextBundle:
    categories = set(selection.categories)
    context = AIContextBundle()

    if AIContextCategory.public_tournaments in categories:
        context.public_tournaments = _public_tournaments(
            db,
            selection.public_tournament_ids,
        )
    if AIContextCategory.owned_tournaments in categories:
        context.owned_tournaments = _owned_tournaments(
            db,
            user,
            selection.owned_tournament_ids,
        )
    if AIContextCategory.registration_management in categories:
        context.registration_management = _registration_management(
            db,
            user,
            selection.registration_tournament_ids,
        )
    if AIContextCategory.assigned_scorer_matches in categories:
        context.assigned_scorer_matches = _assigned_matches(
            db,
            user,
            selection.assigned_match_ids,
        )
    if AIContextCategory.organization_profiles in categories:
        context.organization_profiles = _organization_profiles(
            db,
            user,
            selection.organization_ids,
        )

    serialize_ai_context(context)
    return context
