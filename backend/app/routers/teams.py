from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Notification, Player, Role, Team, TeamStatus, TournamentStatus, User
from ..schemas import TeamIn, TeamOut, TeamReview
from ..security import get_current_user, get_optional_user, require_roles
from ..services.audit import audit
from ..services.moderation import can_view
from ..services.notifications import notify
from ..services.team_members import build_players
from .common import is_owner, require_owner
from .tournaments import validate_squad

router = APIRouter(prefix="/teams", tags=["teams"])

REVIEW_MESSAGES = {
    "approved": ("team_approved", "{team} was approved for {tournament}."),
    "rejected": ("team_rejected", "{team} was not accepted for {tournament}."),
    "changes_requested": ("changes_requested", "{tournament}: the organizer asked for changes to {team}."),
}


def get_team_or_404(db: Session, team_id: int) -> Team:
    team = db.get(Team, team_id)
    if team is None:
        raise HTTPException(404, "Team not found")
    return team


@router.get("/mine", response_model=list[TeamOut])
def my_teams(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.captain))):
    return db.scalars(
        select(Team)
        .where(Team.captain_id == user.id)
        # reusable teams first, then tournament registrations; newest first within each
        .order_by(Team.tournament_id.is_not(None), Team.created_at.desc())
    ).all()


@router.get("/memberships", response_model=list[TeamOut])
def my_memberships(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.player))):
    teams = db.scalars(
        select(Team)
        .join(Player, Player.team_id == Team.id)
        .where(
            Player.user_id == user.id,
            Player.member_status == "accepted",
        )
        .order_by(Team.created_at.desc())
        .distinct()
    ).all()
    return teams


@router.post("/invitations/{player_id}/accept", response_model=TeamOut)
def accept_team_invitation(
    player_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    player = db.get(Player, player_id)
    if player is None or player.user_id != user.id:
        raise HTTPException(404, "Team invitation not found")
    if player.member_status == "declined":
        raise HTTPException(400, "This invitation was declined")
    if player.member_status == "accepted":
        return player.team
    player.member_status = "accepted"
    if user.role == Role.viewer:
        user.role = Role.player
    invitation = db.scalar(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.type == "team_invitation",
            Notification.link == f"/teams/invitations/{player_id}",
        )
    )
    if invitation:
        invitation.type = "team_invitation_accepted"
        invitation.message = f"You accepted the invitation to join {player.team.name}. "
        invitation.link = None  # answered; nothing left to open
        invitation.is_read = True
    notify(db, player.team.captain_id, "team_invitation_accepted",
           f"{user.name} accepted the invitation to join {player.team.name}.",
           f"/teams/{player.team.id}/edit")
    db.commit()
    db.refresh(player.team)
    return player.team


@router.post("/invitations/{player_id}/decline", response_model=dict)
def decline_team_invitation(
    player_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    player = db.get(Player, player_id)
    if player is None or player.user_id != user.id:
        raise HTTPException(404, "Team invitation not found")
    if player.member_status == "accepted":
        raise HTTPException(400, "You have already joined this team")
    player.member_status = "declined"
    invitation = db.scalar(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.type == "team_invitation",
            Notification.link == f"/teams/invitations/{player_id}",
        )
    )
    if invitation:
        invitation.type = "team_invitation_declined"
        invitation.message = f"You declined the invitation to join {player.team.name}. "
        invitation.link = None  # answered; nothing left to open
        invitation.is_read = True
    notify(db, player.team.captain_id, "team_invitation_declined",
           f"{user.name} declined the invitation to join {player.team.name}.",
           f"/teams/{player.team.id}/edit")
    team_name = player.team.name
    db.commit()
    return {"ok": True, "team_name": team_name}


@router.post("", response_model=TeamOut, status_code=201)
def create_team(
    data: TeamIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.captain)),
):
    new_name = data.name.strip().lower()
    existing = db.scalars(
        select(Team).where(
            Team.captain_id == user.id,
            Team.tournament_id.is_(None),
        )
    ).all()
    if any(team.name.lower() == new_name for team in existing):
        raise HTTPException(409, "You already have a team with this name")

    team = Team(
        tournament_id=None,
        name=data.name.strip(),
        captain_id=user.id,
        status=TeamStatus.pending,
    )
    team.players = build_players(db, data.players)
    for player in team.players:
        if player.user_id == user.id:
            player.member_status = "accepted"
    db.add(team)
    db.flush()
    for player in team.players:
        if player.user_id and player.member_status == "pending":
            notify(db, player.user_id, "team_invitation",
                   f"{user.name} invited you to join {team.name}.",
                   f"/teams/invitations/{player.id}")
    db.commit()
    db.refresh(team)
    return team


@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    team = get_team_or_404(db, team_id)
    # Captains and members always see their own team; others only if its tournament is visible.
    can_see = (
        (team.status == TeamStatus.approved and (team.tournament is None or can_view(user, team.tournament)))
        or is_owner(user, team.tournament)
        or (user and user.id == team.captain_id)
        or (
            user
            and any(
                player.user_id == user.id and player.member_status == "accepted"
                for player in team.players
            )
        )
    )
    if not can_see:
        raise HTTPException(404, "Team not found")
    return team


@router.put("/{team_id}", response_model=TeamOut)
def update_team(
    team_id: int,
    data: TeamIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.captain)),
):
    team = get_team_or_404(db, team_id)
    if team.captain_id != user.id:
        raise HTTPException(403, "Only this team's captain can edit it")
    if team.tournament_id is not None and team.status not in (TeamStatus.pending, TeamStatus.changes_requested):
        raise HTTPException(400, "This team can't be edited any more")
    t = team.tournament
    if t is not None and t.status != TournamentStatus.registration_open:
        raise HTTPException(400, "Registration is closed")
    if t is not None:
        validate_squad(t, data)
    new_name = data.name.strip().lower()
    if t is None:
        same_reusable = db.scalars(
            select(Team).where(
                Team.captain_id == user.id,
                Team.tournament_id.is_(None),
            )
        ).all()
        if any(other.id != team.id and other.name.lower() == new_name for other in same_reusable):
            raise HTTPException(409, "You already have a team with this name")
    elif any(
        other.id != team.id and other.status != TeamStatus.rejected and other.name.lower() == new_name
        for other in t.teams
    ):
        raise HTTPException(409, "A team with this name is already registered")

    team.name = data.name.strip()
    team.players = build_players(db, data.players)
    for player in team.players:
        if player.user_id == user.id:
            player.member_status = "accepted"
    team.status = TeamStatus.pending
    db.flush()
    for player in team.players:
        if player.user_id and player.member_status == "pending":
            notify(db, player.user_id, "team_invitation",
                   f"{user.name} invited you to join {team.name}.",
                   f"/teams/invitations/{player.id}")
    if t is not None:
        notify(db, t.organizer_id, "team_updated", f"{team.name} updated its registration for {t.name}.",
               f"/tournaments/{t.id}")
    db.commit()
    return team


@router.post("/{team_id}/review", response_model=TeamOut)
def review_team(
    team_id: int,
    data: TeamReview,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = get_team_or_404(db, team_id)
    t = team.tournament
    if t is None:
        raise HTTPException(400, "Reusable teams cannot be reviewed")
    require_owner(user, t)
    if t.status not in (TournamentStatus.registration_open, TournamentStatus.registration_closed):
        raise HTTPException(400, "Teams can only be reviewed before fixtures are generated")
    if data.decision == "approved":
        approved = sum(1 for x in t.teams if x.status == TeamStatus.approved and x.id != team.id)
        if approved >= t.max_teams:
            raise HTTPException(400, "The tournament already has the maximum number of teams")

    audit(db, user, "team.reviewed",
          f"{team.name} in {t.name}: {team.status.value.replace('_', ' ')} → {data.decision.replace('_', ' ')}",
          entity="team", entity_id=team.id, tournament=t,
          before={"status": team.status, "note": team.review_note},
          after={"status": data.decision, "note": data.note})
    team.status = TeamStatus(data.decision)
    team.review_note = data.note
    type_, template = REVIEW_MESSAGES[data.decision]
    message = template.format(team=team.name, tournament=t.name)
    if data.note:
        message += f" Note: {data.note}"
    if t.hidden_at is None:  # a hidden tournament sends nobody its news
        notify(db, team.captain_id, type_, message, f"/tournaments/{t.id}")
    db.commit()
    return team


@router.delete("/{team_id}", status_code=204)
def withdraw_team(
    team_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = get_team_or_404(db, team_id)
    t = team.tournament
    if t is None:
        # A captain's reusable team. Tournament registrations copied from it keep their squads.
        if team.captain_id != user.id and user.role != Role.admin:
            raise HTTPException(403, "Only the team's captain can delete it")
        for registration in db.scalars(select(Team).where(Team.source_team_id == team.id)):
            registration.source_team_id = None
        player_links = [f"/teams/invitations/{p.id}" for p in team.players]
        if player_links:  # invitations to a deleted team can no longer be answered
            db.execute(delete(Notification).where(
                Notification.type == "team_invitation", Notification.link.in_(player_links)))
        db.delete(team)
        db.commit()
        return
    if team.captain_id != user.id and not is_owner(user, t):
        raise HTTPException(403, "Only the captain or organizer can remove this team")
    if t.matches:
        raise HTTPException(400, "Fixtures exist; the team can't be removed now")
    db.delete(team)
    db.commit()
