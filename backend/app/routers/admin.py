"""Admin-only tools: the platform's audit log (and, next, tournament moderation)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Role, User
from ..schemas import AuditOut
from ..security import require_roles
from ..services.audit_query import MAX_PAGE, audit_page

router = APIRouter(prefix="/admin", tags=["admin"])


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
