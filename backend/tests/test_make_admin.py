"""python -m app.make_admin: the first admin on a new site."""
import pytest

from app.make_admin import make_admin
from app.models import AuditEntry, Role, User
from conftest import TestSession, login, make_user


def test_promotes_an_account_and_records_it(client):
    make_user("first@uni.edu", Role.viewer, name="First Admin")
    assert make_admin("  FIRST@uni.edu ", TestSession).endswith("is now an admin.")
    with TestSession() as db:
        user = db.query(User).filter_by(email="first@uni.edu").one()
        assert user.role == Role.admin
        entry = db.query(AuditEntry).filter_by(action="user.role_changed", entity_id=user.id).one()
        assert entry.actor_id is None and entry.before == {"role": "viewer"} and entry.after == {"role": "admin"}
    # The new admin reaches the admin pages.
    assert client.get("/api/v1/admin/audit-log", headers=login(client, "first@uni.edu")).status_code == 200


def test_is_idempotent_and_refuses_unknown_emails(client):
    make_user("boss@uni.edu", Role.admin)
    assert make_admin("boss@uni.edu", TestSession).endswith("is already an admin.")
    with pytest.raises(SystemExit, match="Sign up on the site first"):
        make_admin("nobody@uni.edu", TestSession)
