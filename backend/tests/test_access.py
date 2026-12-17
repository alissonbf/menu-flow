from datetime import UTC, datetime, timedelta

import pytest
from conftest import PASSWORD, sign_in
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.models import LoginSession, User


def change(client, id, **changes):
    body = {"name": "Nome", "role": "attendant", "active": True} | changes
    return client.put(f"/api/panel/team/{id}", json=body)


def user_id(client):
    return client.get("/api/panel/session").json()["id"]


def test_every_panel_route_requires_login(app):
    client = TestClient(app)
    paths = client.get("/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if not path.startswith("/api/panel") or path == "/api/panel/session":
            continue
        for method in methods:
            response = client.request(method, path.replace("{id}", "1"), json={})
            assert response.status_code == 401, (method, path)
            checked += 1
    assert checked > 20


def test_attendant_permissions(attendant):
    paths = attendant.get("/openapi.json").json()["paths"]
    allowed = set()
    for path, methods in paths.items():
        if not path.startswith("/api/panel") or path.startswith("/api/panel/session"):
            continue
        for method in methods:
            if attendant.request(method, path.replace("{id}", "1"), json={}).status_code != 403:
                allowed.add((method, path))
    assert allowed == {
        ("get", "/api/panel/settings"),
        ("put", "/api/panel/settings/paused"),
        ("get", "/api/panel/menu"),
        ("put", "/api/panel/menu/items/{id}/sold-out"),
        ("put", "/api/panel/menu/options/{id}/sold-out"),
        ("get", "/api/panel/orders"),
        ("post", "/api/panel/orders/{id}/accept"),
        ("post", "/api/panel/orders/{id}/refuse"),
        ("post", "/api/panel/orders/{id}/ready"),
        ("post", "/api/panel/orders/{id}/assign"),
        ("post", "/api/panel/orders/{id}/deliver"),
    }


def test_wrong_password_and_unknown_login_get_the_same_answer(app, db):
    client = TestClient(app)
    answers = [
        client.post("/api/panel/session", json={"login": login, "password": "errada"})
        for login in ("dono", "ninguem", "nulo\x00")
    ]
    assert {answer.status_code for answer in answers} == {400}
    assert len({answer.text for answer in answers}) == 1


def test_login_is_blocked_after_five_wrong_passwords(app, db):
    client = TestClient(app)
    for _ in range(5):
        client.post("/api/panel/session", json={"login": "dono", "password": "errada"})
    response = client.post("/api/panel/session", json={"login": "DONO ", "password": PASSWORD})
    assert response.status_code == 429


def test_cookie_is_protected_and_token_is_not_stored(app, db):
    client = TestClient(app, base_url="https://testserver")
    response = client.post("/api/panel/session", json={"login": "dono", "password": PASSWORD})
    cookie = response.headers["set-cookie"]
    for attribute in ("HttpOnly", "SameSite=strict", "Secure", "Path=/api/panel"):
        assert attribute in cookie
    token = client.cookies["menu_flow_session"]
    assert db.scalar(select(LoginSession.token_hash)) != token


def test_sign_out_ends_the_session(owner):
    token = owner.cookies["menu_flow_session"]
    assert owner.delete("/api/panel/session").status_code == 204
    headers = {"Cookie": f"menu_flow_session={token}"}
    assert owner.get("/api/panel/session", headers=headers).status_code == 401


def test_expired_session_is_refused(owner, db):
    db.execute(update(LoginSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert owner.get("/api/panel/session").status_code == 401


def test_changing_password_keeps_only_this_device(app, owner):
    other = sign_in(app, "dono")
    body = {"current": PASSWORD, "new": "outra-senha-boa"}
    assert owner.put("/api/panel/session/password", json=body).status_code == 204
    assert owner.get("/api/panel/session").status_code == 200
    assert other.get("/api/panel/session").status_code == 401
    sign_in(app, "dono", "outra-senha-boa")


def test_changing_password_requires_the_current_one(owner):
    body = {"current": "errada", "new": "outra-senha-boa"}
    assert owner.put("/api/panel/session/password", json=body).status_code == 400


@pytest.mark.parametrize("changes", [{"active": False}, {"password": "senha-nova-dada"}])
def test_deactivating_or_resetting_password_disconnects(owner, attendant, changes):
    assert change(owner, user_id(attendant), **changes).status_code == 200
    assert attendant.get("/api/panel/session").status_code == 401


def test_inactive_user_cannot_sign_in(app, owner, attendant):
    change(owner, user_id(attendant), active=False)
    body = {"login": "ana", "password": PASSWORD}
    assert TestClient(app).post("/api/panel/session", json=body).status_code == 400


@pytest.mark.parametrize("changes", [{"active": False}, {"role": "attendant"}])
def test_last_owner_cannot_be_removed(owner, changes):
    body = {"role": "owner"} | changes
    assert change(owner, user_id(owner), **body).status_code == 409


def test_owner_can_leave_when_there_is_another(app, owner, attendant, db):
    assert change(owner, user_id(attendant), role="owner").status_code == 200
    assert change(owner, user_id(owner), role="attendant").status_code == 200
    assert db.scalars(select(User.login).where(User.role == "owner")).all() == ["ana"]


def test_login_must_be_unique(owner, attendant):
    body = {"name": "Outra", "login": "ANA", "role": "attendant", "password": PASSWORD}
    assert owner.post("/api/panel/team", json=body).status_code == 409


def test_passwords_never_leave_the_server(owner, attendant):
    team = owner.get("/api/panel/team")
    assert len(team.json()) == 2
    assert "argon2" not in team.text
