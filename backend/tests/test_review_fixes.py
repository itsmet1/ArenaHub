"""Regression tests for issues found when reviewing the tournament backend before merging."""
import pytest
from pydantic import ValidationError

from conftest import create_tournament, open_registration, players, setup_with_teams
from app.config import Settings


def test_null_for_required_field_is_rejected_not_a_crash(client, users):
    t = create_tournament(client, users["org"])
    for body in ({"name": None}, {"max_teams": None}):
        r = client.patch(f"/api/v1/tournaments/{t['id']}", json=body, headers=users["org"])
        assert r.status_code == 422, (body, r.text)
    # leaving fields out still works
    r = client.patch(f"/api/v1/tournaments/{t['id']}", json={"venue": "Field B"}, headers=users["org"])
    assert r.status_code == 200 and r.json()["name"] == t["name"]


def test_team_limit_cannot_drop_below_approved_teams(client, users):
    tid, _ = setup_with_teams(client, users, 4)
    client.patch(f"/api/v1/tournaments/{tid}/status", json={"status": "registration_open"}, headers=users["org"])
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"max_teams": 3}, headers=users["org"])
    assert r.status_code == 400
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"max_teams": 4}, headers=users["org"])
    assert r.status_code == 200


def test_team_limit_frozen_once_fixtures_exist(client, users):
    tid, _ = setup_with_teams(client, users, 4)
    assert client.post(f"/api/v1/tournaments/{tid}/fixtures", json={}, headers=users["org"]).status_code == 201
    r = client.patch(f"/api/v1/tournaments/{tid}", json={"max_teams": 16}, headers=users["org"])
    assert r.status_code == 400
    # other edits are still fine
    assert client.patch(f"/api/v1/tournaments/{tid}", json={"venue": "Main pitch"}, headers=users["org"]).status_code == 200


def test_rename_to_existing_team_name_is_blocked(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Lions", "players": players(3)},
                headers=users["cap1"])
    tigers = client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Tigers", "players": players(3)},
                         headers=users["cap2"]).json()
    r = client.put(f"/api/v1/teams/{tigers['id']}", json={"name": " lions ", "players": players(3)},
                   headers=users["cap2"])
    assert r.status_code == 409
    # keeping your own name is fine
    r = client.put(f"/api/v1/teams/{tigers['id']}", json={"name": "Tigers", "players": players(4)},
                   headers=users["cap2"])
    assert r.status_code == 200


def test_demoted_captain_cannot_edit_team(client, users):
    t = create_tournament(client, users["org"])
    open_registration(client, users["org"], t["id"])
    team = client.post(f"/api/v1/tournaments/{t['id']}/teams", json={"name": "Lions", "players": players(3)},
                       headers=users["cap1"]).json()
    me = client.get("/api/v1/auth/me", headers=users["cap1"]).json()
    client.patch(f"/api/v1/users/{me['id']}/role", json={"role": "viewer"}, headers=users["admin"])
    r = client.put(f"/api/v1/teams/{team['id']}", json={"name": "Lions FC", "players": players(3)},
                   headers=users["cap1"])
    assert r.status_code == 403


def test_draft_standings_hidden_from_public(client, users):
    t = create_tournament(client, users["org"], fmt="league")
    assert client.get(f"/api/v1/tournaments/{t['id']}/standings").status_code == 404
    assert client.get(f"/api/v1/tournaments/{t['id']}/standings", headers=users["org"]).status_code == 200


def test_production_refuses_default_secret_key():
    with pytest.raises(ValidationError):
        Settings(env="production")
    with pytest.raises(ValidationError):
        Settings(env="production", secret_key="too-short")
    https = {"cors_origins": ["https://arena.example"], "app_base_url": "https://arena.example"}
    assert Settings(env="production", secret_key="x" * 40, **https).env == "production"
    assert Settings(env="development").secret_key  # dev default allowed locally
