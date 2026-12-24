"""Times leave the API with a UTC offset, also on SQLite (which stores them without one), so
browsers don't read "just now" as hours ago or ahead."""
from datetime import datetime, timedelta, timezone

from conftest import create_tournament, open_registration, players

API = "/api/v1"


def aware_and_recent(value: str) -> bool:
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return t.utcoffset() == timedelta(0) and abs(datetime.now(timezone.utc) - t) < timedelta(minutes=1)


def test_api_times_carry_a_utc_offset(client, users):
    t = create_tournament(client, users["org"])
    assert aware_and_recent(t["created_at"])
    open_registration(client, users["org"], t["id"])
    client.post(f"{API}/tournaments/{t['id']}/teams", json={"name": "Alpha", "players": players(3)}, headers=users["cap1"])
    note = client.get(f"{API}/notifications", headers=users["org"]).json()[0]
    assert aware_and_recent(note["created_at"])
    entry = client.get(f"{API}/admin/audit-log", headers=users["admin"]).json()[0]
    assert aware_and_recent(entry["created_at"])
    hidden = client.post(f"{API}/admin/tournaments/{t['id']}/hide", json={"reason": "Testing the clock."},
                         headers=users["admin"]).json()
    assert aware_and_recent(hidden["hidden_at"])
