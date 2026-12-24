"""Admin-only tools: tournament moderation and the platform's audit log."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Role, Tournament, User, utcnow
from ..schemas import AuditOut, HideIn, TournamentOut
from ..security import require_roles
from ..services.audit import audit
from ..services.audit_query import MAX_PAGE, audit_page
from ..services.notifications import notify
from .common import get_tournament_or_404, tournament_out, tournament_outs

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------- Moderation ----------
@router.get("/tournaments", response_model=list[TournamentOut])
def all_tournaments(
    q: str | None = Query(default=None, max_length=100),
    hidden: bool | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    """Every tournament, drafts and hidden ones included. `q` searches names; `hidden` filters."""
    query = select(Tournament).order_by(Tournament.created_at.desc())
    if q and q.strip():
        query = query.where(func.lower(Tournament.name).contains(q.strip().lower()))
    if hidden is not None:
        query = query.where(Tournament.hidden_at.is_not(None) if hidden else Tournament.hidden_at.is_(None))
    return tournament_outs(db, admin, list(db.scalars(query)))


@router.post("/tournaments/{tournament_id}/hide", response_model=TournamentOut)
def hide_tournament(
    tournament_id: int,
    data: HideIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    """Take a tournament down: only its organizer and admins see it until it's unhidden."""
    t = get_tournament_or_404(db, tournament_id)
    if t.hidden_at is not None:
        raise HTTPException(409, "This tournament is already hidden")
    t.hidden_at, t.hidden_by_id, t.hidden_reason = utcnow(), admin.id, data.reason
    audit(db, admin, "tournament.hidden", f"Hid {t.name}: {data.reason}", entity="tournament", entity_id=t.id,
          tournament=t, before={"hidden": False}, after={"hidden": True, "reason": data.reason})
    notify(db, t.organizer_id, "tournament_hidden",
           f"An admin hid {t.name}: {data.reason} Only you and the admins can see it until it's unhidden.",
           f"/tournaments/{t.id}")
    db.commit()
    return tournament_out(db, admin, t)


@router.post("/tournaments/{tournament_id}/unhide", response_model=TournamentOut)
def unhide_tournament(
    tournament_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    t = get_tournament_or_404(db, tournament_id)
    if t.hidden_at is None:
        raise HTTPException(409, "This tournament isn't hidden")
    audit(db, admin, "tournament.unhidden", f"Unhid {t.name}", entity="tournament", entity_id=t.id,
          tournament=t, before={"hidden": True, "reason": t.hidden_reason}, after={"hidden": False})
    t.hidden_at, t.hidden_by_id, t.hidden_reason = None, None, None
    notify(db, t.organizer_id, "tournament_unhidden", f"{t.name} is visible again.", f"/tournaments/{t.id}")
    db.commit()
    return tournament_out(db, admin, t)


# ---------- Audit log ----------
@router.get("/audit-log", response_model=list[AuditOut])
def audit_log(
    tournament_id: int | None = None,
    actor_id: int | None = None,
    action: str | None = Query(default=None, max_length=40),
    before_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(Role.admin)),
):
    """Every recorded change, newest first. Page with before_id = the last id you got."""
    return audit_page(db, tournament_id=tournament_id, actor_id=actor_id, action=action,
                      before_id=before_id, limit=limit)
