from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Player, Role, Team, TeamStatus, TournamentStatus, User
from ..schemas import TeamIn, TeamOut, TeamReview
from ..security import get_current_user, get_optional_user, require_roles
from ..services.notifications import notify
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
        select(Team).where(Team.captain_id == user.id).order_by(Team.created_at.desc())
    ).all()


@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    team = get_team_or_404(db, team_id)
    can_see = (
        team.status == TeamStatus.approved
        or is_owner(user, team.tournament)
        or (user and user.id == team.captain_id)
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
    if team.status not in (TeamStatus.pending, TeamStatus.changes_requested):
        raise HTTPException(400, "This team can't be edited any more")
    t = team.tournament
    if t.status != TournamentStatus.registration_open:
        raise HTTPException(400, "Registration is closed")
    validate_squad(t, data)
    new_name = data.name.strip().lower()
    if any(
        other.id != team.id and other.status != TeamStatus.rejected and other.name.lower() == new_name
        for other in t.teams
    ):
        raise HTTPException(409, "A team with this name is already registered")

    team.name = data.name.strip()
    team.players = [Player(**p.model_dump()) for p in data.players]
    team.status = TeamStatus.pending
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
    require_owner(user, t)
    if t.status not in (TournamentStatus.registration_open, TournamentStatus.registration_closed):
        raise HTTPException(400, "Teams can only be reviewed before fixtures are generated")
    if data.decision == "approved":
        approved = sum(1 for x in t.teams if x.status == TeamStatus.approved and x.id != team.id)
        if approved >= t.max_teams:
            raise HTTPException(400, "The tournament already has the maximum number of teams")

    team.status = TeamStatus(data.decision)
    team.review_note = data.note
    type_, template = REVIEW_MESSAGES[data.decision]
    message = template.format(team=team.name, tournament=t.name)
    if data.note:
        message += f" Note: {data.note}"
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
    if team.captain_id != user.id and not is_owner(user, t):
        raise HTTPException(403, "Only the captain or organizer can remove this team")
    if t.matches:
        raise HTTPException(400, "Fixtures exist; the team can't be removed now")
    db.delete(team)
    db.commit()
