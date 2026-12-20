import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models import (
    Match,
    MatchStatus,
    Notification,
    Organization,
    OrganizationMember,
    OrganizationMemberRole,
    OrganizationMemberStatus,
    OrganizationStatus,
    Player,
    Team,
    TeamStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
    User,
)
from app.routers.common import TournamentCapability, has_tournament_permission
from app.services.ai.contracts import AIContextCategory, AIContextSelection
from app.services.ai.context import (
    AIContextAccessError,
    AIContextSizeLimitError,
    MAX_CONTEXT_BYTES,
    build_ai_context,
    serialize_ai_context,
)
from conftest import TestSession


def get_user(db, username):
    return db.scalar(select(User).where(User.username == username))


def add_organization(db, owner, slug, status=OrganizationStatus.active):
    organization = Organization(
        name=f"Organization {slug}",
        slug=slug,
        owner_user_id=owner.id,
        status=status,
    )
    db.add(organization)
    db.flush()
    return organization


def add_member(db, organization, username, role, status):
    member = OrganizationMember(
        organization_id=organization.id,
        user_id=get_user(db, username).id,
        role=role,
        status=status,
    )
    db.add(member)
    db.flush()
    return member


def add_tournament(
    db,
    name,
    creator,
    owner_user=None,
    owner_organization=None,
    status=TournamentStatus.registration_open,
):
    tournament = Tournament(
        name=name,
        sport="football",
        format=TournamentFormat.league,
        status=status,
        start_date="2026-12-20",
        end_date="2026-12-22",
        organizer_id=creator.id,
        owner_user=owner_user,
        owner_organization=owner_organization,
    )
    db.add(tournament)
    db.flush()
    return tournament


def selection(*categories, **resource_ids):
    return AIContextSelection(categories=list(categories), **resource_ids)


def test_public_context_contains_only_non_draft_allowlisted_fields(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        public = add_tournament(db, "Public Cup", owner, owner_user=owner)
        add_tournament(
            db,
            "Private Draft",
            owner,
            owner_user=owner,
            status=TournamentStatus.draft,
        )
        db.add_all(
            [
                Team(
                    tournament_id=public.id,
                    name="Approved Team",
                    captain_id=get_user(db, "cap1").id,
                    status=TeamStatus.approved,
                ),
                Team(
                    tournament_id=public.id,
                    name="Pending Team",
                    captain_id=get_user(db, "cap2").id,
                    status=TeamStatus.pending,
                ),
            ]
        )
        db.flush()

        context = build_ai_context(
            db,
            viewer,
            selection(AIContextCategory.public_tournaments),
        )

        assert [item.name for item in context.public_tournaments] == ["Public Cup"]
        projection = context.public_tournaments[0].model_dump()
        assert projection == {
            "name": "Public Cup",
            "sport": "football",
            "format": "league",
            "status": "registration_open",
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "approved_count": 1,
        }


def test_public_context_rejects_draft_and_unknown_explicit_ids(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        draft = add_tournament(
            db,
            "Draft Cup",
            owner,
            owner_user=owner,
            status=TournamentStatus.draft,
        )

        for requested_id in (draft.id, 99999):
            with pytest.raises(AIContextAccessError):
                build_ai_context(
                    db,
                    viewer,
                    selection(
                        AIContextCategory.public_tournaments,
                        public_tournament_ids=[requested_id],
                    ),
                )


def test_owned_context_uses_owner_fields_not_creator_or_org_membership(users):
    with TestSession() as db:
        creator = get_user(db, "org")
        owner = get_user(db, "org2")
        organization = add_organization(db, owner, "owned-context")
        add_member(
            db,
            organization,
            "org",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )
        transferred = add_tournament(
            db,
            "Transferred Cup",
            creator,
            owner_user=owner,
            status=TournamentStatus.draft,
        )

        owner_context = build_ai_context(
            db,
            owner,
            selection(
                AIContextCategory.owned_tournaments,
                owned_tournament_ids=[transferred.id],
            ),
        )
        assert [item.name for item in owner_context.owned_tournaments] == [
            "Transferred Cup"
        ]

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                creator,
                selection(
                    AIContextCategory.owned_tournaments,
                    owned_tournament_ids=[transferred.id],
                ),
            )

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                get_user(db, "viewer"),
                selection(
                    AIContextCategory.owned_tournaments,
                    owned_tournament_ids=[transferred.id],
                ),
            )


def test_organization_owner_admin_manager_and_staff_get_distinct_summaries(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        organization = add_organization(db, owner, "role-context")
        admin = add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )
        manager = add_member(
            db,
            organization,
            "cap2",
            OrganizationMemberRole.manager,
            OrganizationMemberStatus.active,
        )
        staff = add_member(
            db,
            organization,
            "cap3",
            OrganizationMemberRole.staff,
            OrganizationMemberStatus.active,
        )
        tournament = add_tournament(
            db,
            "Organization Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )
        owned_context = build_ai_context(
            db,
            owner,
            selection(
                AIContextCategory.owned_tournaments,
                owned_tournament_ids=[tournament.id],
            ),
        )
        assert [item.name for item in owned_context.owned_tournaments] == [
            "Organization Cup"
        ]
        db.add_all(
            [
                Team(
                    tournament_id=tournament.id,
                    name="Approved Team",
                    captain_id=get_user(db, "cap6").id,
                    status=TeamStatus.approved,
                ),
                Team(
                    tournament_id=tournament.id,
                    name="Pending Team",
                    captain_id=get_user(db, "cap7").id,
                    status=TeamStatus.pending,
                ),
            ]
        )
        db.flush()

        for user in (owner, admin.user, manager.user):
            context = build_ai_context(
                db,
                user,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament.id],
                ),
            )
            summary = context.registration_management[0]
            assert summary.approved_count == 1
            assert summary.pending_count == 1

        staff_context = build_ai_context(
            db,
            staff.user,
            selection(
                AIContextCategory.registration_management,
                registration_tournament_ids=[tournament.id],
            ),
        )
        staff_summary = staff_context.registration_management[0]
        assert staff_summary.approved_count == 1
        assert staff_summary.pending_count is None

        assert has_tournament_permission(
            db,
            manager.user,
            tournament,
            TournamentCapability.manage_registrations,
        )
        assert not has_tournament_permission(
            db,
            staff.user,
            tournament,
            TournamentCapability.manage_registrations,
        )
        assert not has_tournament_permission(
            db,
            get_user(db, "scorer"),
            tournament,
            TournamentCapability.override_scores,
        )


@pytest.mark.parametrize(
    ("username", "role", "status"),
    [
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.invited),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.invited),
        ("cap6", OrganizationMemberRole.staff, OrganizationMemberStatus.invited),
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.suspended),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.suspended),
        ("cap6", OrganizationMemberRole.staff, OrganizationMemberStatus.suspended),
    ],
)
def test_invited_and_suspended_members_cannot_retrieve_registration_context(
    users, username, role, status
):
    with TestSession() as db:
        organization = add_organization(db, get_user(db, "org"), f"inactive-{username}")
        member = add_member(db, organization, username, role, status)
        tournament = add_tournament(
            db,
            f"Inactive {username} Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                member.user,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament.id],
                ),
            )


def test_suspended_organization_grants_no_ordinary_member_context(users):
    with TestSession() as db:
        organization = add_organization(
            db,
            get_user(db, "org"),
            "suspended-context",
        )
        member = add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )
        tournament = add_tournament(
            db,
            "Suspended Organization Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )
        organization.status = OrganizationStatus.suspended
        db.flush()

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                member.user,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament.id],
                ),
            )


def test_membership_in_another_organization_does_not_grant_context(users):
    with TestSession() as db:
        owner_a = get_user(db, "org")
        owner_b = get_user(db, "org2")
        organization_a = add_organization(db, owner_a, "tenant-a")
        organization_b = add_organization(db, owner_b, "tenant-b")
        member = add_member(
            db,
            organization_a,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )
        tournament_b = add_tournament(
            db,
            "Tenant B Cup",
            owner_b,
            owner_organization=organization_b,
        )

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                member.user,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament_b.id],
                ),
            )


def test_global_organizer_does_not_gain_organization_context(users):
    with TestSession() as db:
        organization = add_organization(
            db,
            get_user(db, "org"),
            "organizer-no-context",
        )
        tournament = add_tournament(
            db,
            "Unrelated Organization Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )
        unrelated_organizer = get_user(db, "org2")

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                unrelated_organizer,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament.id],
                ),
            )


def test_platform_admin_uses_existing_capability_and_org_detail_overrides(users):
    with TestSession() as db:
        organization = add_organization(
            db,
            get_user(db, "org"),
            "admin-visible",
            status=OrganizationStatus.suspended,
        )
        tournament = add_tournament(
            db,
            "Platform Admin Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )
        admin = get_user(db, "admin")

        context = build_ai_context(
            db,
            admin,
            selection(
                AIContextCategory.registration_management,
                registration_tournament_ids=[tournament.id],
            ),
        )
        assert context.registration_management[0].name == "Platform Admin Cup"
        assert context.registration_management[0].pending_count == 0

        profile = build_ai_context(
            db,
            admin,
            selection(
                AIContextCategory.organization_profiles,
                organization_ids=[organization.id],
            ),
        )
        assert profile.organization_profiles[0].name == "Organization admin-visible"
        assert profile.organization_profiles[0].access_role is None


def test_owned_context_remains_ownership_only_for_org_admins_and_platform_admins(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        organization = add_organization(db, owner, "ownership-only")
        admin_member = add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )
        manager_member = add_member(
            db,
            organization,
            "cap2",
            OrganizationMemberRole.manager,
            OrganizationMemberStatus.active,
        )
        staff_member = add_member(
            db,
            organization,
            "cap3",
            OrganizationMemberRole.staff,
            OrganizationMemberStatus.active,
        )
        tournament = add_tournament(
            db,
            "Ownership Only Cup",
            get_user(db, "org2"),
            owner_organization=organization,
        )

        for user in (
            admin_member.user,
            manager_member.user,
            staff_member.user,
            get_user(db, "admin"),
        ):
            with pytest.raises(AIContextAccessError):
                build_ai_context(
                    db,
                    user,
                    selection(
                        AIContextCategory.owned_tournaments,
                        owned_tournament_ids=[tournament.id],
                    ),
                )


def test_assigned_scorer_context_contains_only_own_assigned_matches(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        tournament = add_tournament(db, "Scorer Cup", owner, owner_user=owner)
        home = Team(
            tournament_id=tournament.id,
            name="Home",
            captain_id=get_user(db, "cap1").id,
            status=TeamStatus.approved,
        )
        away = Team(
            tournament_id=tournament.id,
            name="Away",
            captain_id=get_user(db, "cap2").id,
            status=TeamStatus.approved,
        )
        db.add_all([home, away])
        db.flush()
        assigned = Match(
            tournament_id=tournament.id,
            round=1,
            round_name="Final",
            position=1,
            home_team_id=home.id,
            away_team_id=away.id,
            scheduled_at="2026-12-20 15:00",
            status=MatchStatus.completed,
            home_score=1,
            away_score=0,
            scorer_id=get_user(db, "scorer").id,
        )
        unassigned = Match(
            tournament_id=tournament.id,
            round=1,
            round_name="Semi-final",
            position=2,
            status=MatchStatus.scheduled,
            scorer_id=None,
        )
        db.add_all([assigned, unassigned])
        db.flush()

        scorer_context = build_ai_context(
            db,
            get_user(db, "scorer"),
            selection(AIContextCategory.assigned_scorer_matches),
        )
        assert len(scorer_context.assigned_scorer_matches) == 1
        assert scorer_context.assigned_scorer_matches[0].home_team == "Home"
        assert scorer_context.assigned_scorer_matches[0].status == "completed"
        assert not has_tournament_permission(
            db,
            get_user(db, "scorer"),
            tournament,
            TournamentCapability.override_scores,
        )
        assert "scorer_id" not in scorer_context.assigned_scorer_matches[0].model_dump()
        assert "can_override_score" not in scorer_context.assigned_scorer_matches[0].model_dump()

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                get_user(db, "scorer2"),
                selection(
                    AIContextCategory.assigned_scorer_matches,
                    assigned_match_ids=[assigned.id],
                ),
            )
        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                get_user(db, "scorer"),
                selection(
                    AIContextCategory.assigned_scorer_matches,
                    assigned_match_ids=[unassigned.id],
                ),
            )


def test_participant_cannot_retrieve_private_registration_context(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        tournament = add_tournament(db, "Participant Cup", owner, owner_user=owner)
        team = Team(
            tournament_id=tournament.id,
            name="Private Pending Team",
            captain_id=get_user(db, "cap1").id,
            status=TeamStatus.pending,
        )
        db.add(team)
        db.flush()
        participant = get_user(db, "cap7")
        db.add(
            Player(
                team_id=team.id,
                user_id=participant.id,
                name="Accepted Participant",
                member_status="accepted",
            )
        )
        db.flush()

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                participant,
                selection(
                    AIContextCategory.registration_management,
                    registration_tournament_ids=[tournament.id],
                ),
            )


def test_organization_profile_only_includes_active_user_relationship(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        organization = add_organization(db, owner, "profile-context")
        owner_context = build_ai_context(
            db,
            owner,
            selection(
                AIContextCategory.organization_profiles,
                organization_ids=[organization.id],
            ),
        )
        assert owner_context.organization_profiles[0].access_role == "owner"

        member = add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.manager,
            OrganizationMemberStatus.active,
        )
        add_member(
            db,
            organization,
            "cap2",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.invited,
        )

        member_context = build_ai_context(
            db,
            member.user,
            selection(
                AIContextCategory.organization_profiles,
                organization_ids=[organization.id],
            ),
        )
        assert member_context.organization_profiles[0].access_role == "manager"

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                get_user(db, "cap2"),
                selection(
                    AIContextCategory.organization_profiles,
                    organization_ids=[organization.id],
                ),
            )


def test_suspended_organization_profile_is_only_available_to_platform_admin(users):
    with TestSession() as db:
        organization = add_organization(
            db,
            get_user(db, "org"),
            "suspended-profile",
            status=OrganizationStatus.suspended,
        )
        active_member = add_member(
            db,
            organization,
            "cap1",
            OrganizationMemberRole.admin,
            OrganizationMemberStatus.active,
        )

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                active_member.user,
                selection(
                    AIContextCategory.organization_profiles,
                    organization_ids=[organization.id],
                ),
            )

        admin_context = build_ai_context(
            db,
            get_user(db, "admin"),
            selection(
                AIContextCategory.organization_profiles,
                organization_ids=[organization.id],
            ),
        )
        assert admin_context.organization_profiles[0].slug == "suspended-profile"


@pytest.mark.parametrize(
    ("username", "role", "status"),
    [
        ("cap1", OrganizationMemberRole.admin, OrganizationMemberStatus.active),
        ("cap2", OrganizationMemberRole.manager, OrganizationMemberStatus.active),
        ("cap3", OrganizationMemberRole.staff, OrganizationMemberStatus.active),
    ],
)
def test_each_active_organization_role_can_read_own_profile(
    users, username, role, status
):
    with TestSession() as db:
        organization = add_organization(db, get_user(db, "org"), f"profile-{username}")
        member = add_member(db, organization, username, role, status)

        context = build_ai_context(
            db,
            member.user,
            selection(
                AIContextCategory.organization_profiles,
                organization_ids=[organization.id],
            ),
        )

        assert context.organization_profiles[0].access_role == role.value


@pytest.mark.parametrize(
    ("username", "role", "status"),
    [
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.invited),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.invited),
        ("cap6", OrganizationMemberRole.staff, OrganizationMemberStatus.invited),
        ("cap4", OrganizationMemberRole.admin, OrganizationMemberStatus.suspended),
        ("cap5", OrganizationMemberRole.manager, OrganizationMemberStatus.suspended),
        ("cap6", OrganizationMemberRole.staff, OrganizationMemberStatus.suspended),
    ],
)
def test_inactive_organization_roles_cannot_read_profile(
    users, username, role, status
):
    with TestSession() as db:
        organization = add_organization(db, get_user(db, "org"), f"profile-{username}-{status.value}")
        member = add_member(db, organization, username, role, status)

        with pytest.raises(AIContextAccessError):
            build_ai_context(
                db,
                member.user,
                selection(
                    AIContextCategory.organization_profiles,
                    organization_ids=[organization.id],
                ),
            )


def test_context_selection_rejects_unscoped_or_invalid_resource_ids():
    with pytest.raises(ValidationError):
        AIContextSelection(public_tournament_ids=[1])
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[AIContextCategory.public_tournaments],
            public_tournament_ids=[0],
        )
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[AIContextCategory.public_tournaments],
            public_tournament_ids=[True],
        )
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[AIContextCategory.public_tournaments],
            public_tournament_ids=[1, 1],
        )
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[AIContextCategory.public_tournaments],
            user_id=1,
        )
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[
                AIContextCategory.public_tournaments,
                AIContextCategory.public_tournaments,
            ]
        )
    with pytest.raises(ValidationError):
        AIContextSelection(
            categories=[AIContextCategory.public_tournaments],
            public_tournament_ids=[1, 2, 3, 4, 5],
        )
    with pytest.raises(ValidationError):
        AIContextSelection(categories=["arbitrary_sql"])


def test_context_results_are_bounded_and_empty_context_is_safe(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        for index in range(7):
            add_tournament(
                db,
                f"Public Cup {index}",
                owner,
                owner_user=owner,
            )

        context = build_ai_context(
            db,
            viewer,
            selection(AIContextCategory.public_tournaments),
        )
        assert len(context.public_tournaments) <= 4

        empty = build_ai_context(db, viewer, AIContextSelection())
        assert empty.is_empty()
        assert serialize_ai_context(empty) == "{}"


def test_selecting_all_categories_cannot_exceed_combined_record_limit(users):
    with TestSession() as db:
        owner = get_user(db, "admin")
        for index in range(8):
            tournament = add_tournament(
                db,
                f"Bounded Cup {index}",
                owner,
                owner_user=owner,
            )
            db.add(
                Match(
                    tournament_id=tournament.id,
                    round=1,
                    round_name="Round 1",
                    position=1,
                    status=MatchStatus.scheduled,
                    scorer_id=owner.id,
                )
            )
        viewer = get_user(db, "viewer")
        for index in range(8):
            add_organization(db, viewer, f"profile-bound-{index}")

        context = build_ai_context(
            db,
            owner,
            selection(*list(AIContextCategory)),
        )

        result_count = sum(
            len(getattr(context, category.value))
            for category in AIContextCategory
        )
        assert len(context.public_tournaments) == 4
        assert len(context.owned_tournaments) == 4
        assert len(context.registration_management) == 4
        assert len(context.assigned_scorer_matches) == 4
        assert result_count <= 20

        profile_context = build_ai_context(
            db,
            viewer,
            selection(AIContextCategory.organization_profiles),
        )
        assert len(profile_context.organization_profiles) == 4


def test_context_serialization_enforces_byte_limit(users, monkeypatch):
    import app.services.ai.context as context_service

    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        add_tournament(db, "Large Context Cup", owner, owner_user=owner)
        monkeypatch.setattr(context_service, "MAX_CONTEXT_BYTES", 1)

        with pytest.raises(AIContextSizeLimitError):
            build_ai_context(
                db,
                viewer,
                selection(AIContextCategory.public_tournaments),
            )


def test_large_persisted_name_cannot_exceed_context_size_limit(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        add_tournament(
            db,
            "x" * (MAX_CONTEXT_BYTES + 1),
            owner,
            owner_user=owner,
        )

        with pytest.raises(AIContextSizeLimitError):
            build_ai_context(
                db,
                viewer,
                selection(AIContextCategory.public_tournaments),
            )


def test_projections_exclude_credentials_contacts_and_notification_content(users):
    with TestSession() as db:
        owner = get_user(db, "org")
        viewer = get_user(db, "viewer")
        add_tournament(db, "Safe Public Cup", owner, owner_user=owner)
        db.add(
            Notification(
                user_id=viewer.id,
                type="test",
                message="private notification text must stay out of context",
                link="/private/notification",
            )
        )
        db.flush()
        context = build_ai_context(
            db,
            viewer,
            selection(AIContextCategory.public_tournaments),
        )
        serialized = serialize_ai_context(context)

        for prohibited in (
            owner.email,
            owner.password_hash,
            "stream_key",
            "password_hash",
            "access_token",
            "notifications",
            "private notification text must stay out of context",
            "message",
            "link",
        ):
            assert prohibited not in serialized
