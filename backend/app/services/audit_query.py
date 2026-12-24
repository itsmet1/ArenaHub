"""Reading the audit log: newest first, in pages (pass the last id seen as before_id)."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import AuditEntry

MAX_PAGE = 100


def audit_page(
    db: Session,
    *,
    tournament_id: int | None = None,
    actor_id: int | None = None,
    action: str | None = None,
    before_id: int | None = None,
    limit: int = 50,
) -> list[AuditEntry]:
    query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(max(1, min(limit, MAX_PAGE)))
    if tournament_id is not None:
        query = query.where(AuditEntry.tournament_id == tournament_id)
    if actor_id is not None:
        query = query.where(AuditEntry.actor_id == actor_id)
    if action:  # "match" matches every match.* action; "match.result_corrected" just that one
        query = query.where(or_(AuditEntry.action == action, AuditEntry.action.startswith(f"{action}.")))
    if before_id is not None:
        query = query.where(AuditEntry.id < before_id)
    return list(db.scalars(query))
