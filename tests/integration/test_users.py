from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import now_utc
from app.core.models import LoginSession, User
from app.features.users.service import digest

ROOT = "/api/v1"
PASSWORD = "example-test-password"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_registration_and_login(client, register):
    user, tokens = register("Student")
    assert user["login"] == "student"
    assert set(user) == {"id", "first_name", "last_name", "login"}
    assert client.get(f"{ROOT}/users/me").status_code == 401
    assert (
        client.get(
            f"{ROOT}/users/me", headers=bearer(tokens["access_token"])
        ).json()
        == user
    )

    duplicate = client.post(
        f"{ROOT}/auth/register",
        json={
            "login": "student",
            "first_name": "Ирина",
            "last_name": "Ким",
            "password": PASSWORD,
        },
    )
    assert duplicate.status_code == 409
    wrong = client.post(
        f"{ROOT}/auth/login",
        json={"login": "student", "password": "incorrect"},
    )
    assert wrong.status_code == 401

    with Session(client.app.state.engine) as db:
        stored = db.scalar(select(User)).password_hash
        session = db.scalar(select(LoginSession))
        assert PASSWORD not in stored
        assert session.access_hash != tokens["access_token"]
        assert session.refresh_hash != tokens["refresh_token"]


def test_token_rotation_and_logout(client, register):
    _, tokens = register()
    body = {"refresh_token": tokens["refresh_token"]}
    result = client.post(f"{ROOT}/auth/refresh", json=body)
    assert result.status_code == 200
    new = result.json()
    assert new["refresh_token"] != body["refresh_token"]
    assert client.post(f"{ROOT}/auth/refresh", json=body).status_code == 401
    old = bearer(tokens["access_token"])
    assert client.get(f"{ROOT}/users/me", headers=old).status_code == 401
    headers = bearer(new["access_token"])
    assert (
        client.post(f"{ROOT}/auth/logout", headers=headers).status_code == 204
    )
    result = client.post(
        f"{ROOT}/auth/refresh", json={"refresh_token": new["refresh_token"]}
    )
    assert result.status_code == 401


def test_browser_session_survives_reload_without_week_cookie(client, register):
    user, _ = register()
    opened = client.post(
        f"{ROOT}/auth/session",
        json={"login": user["login"], "password": PASSWORD},
    )
    assert opened.status_code == 200
    assert set(opened.json()) == {"access_token"}
    cookie = opened.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Max-Age=" not in cookie

    restored = client.put(f"{ROOT}/auth/session")
    assert restored.status_code == 200
    assert restored.json()["access_token"] != opened.json()["access_token"]
    assert client.put(f"{ROOT}/auth/session").status_code == 200


def test_remembered_session_keeps_week_expiry_and_logout_revokes(
    client, register
):
    user, _ = register()
    opened = client.post(
        f"{ROOT}/auth/session",
        json={
            "login": user["login"],
            "password": PASSWORD,
            "remember_me": True,
        },
    )
    assert opened.status_code == 200
    cookie = opened.headers["set-cookie"]
    assert "Max-Age=604800" in cookie

    first_cookie = client.cookies.get("py_todo_session")
    first_hash = digest(first_cookie.split(".", 1)[1])
    with Session(client.app.state.engine) as db:
        first_expiry = db.get(LoginSession, first_hash).refresh_expires_at

    restored = client.put(f"{ROOT}/auth/session")
    assert restored.status_code == 200
    assert "Max-Age=" in restored.headers["set-cookie"]
    current_cookie = client.cookies.get("py_todo_session")
    refresh_hash = digest(current_cookie.split(".", 1)[1])
    with Session(client.app.state.engine) as db:
        current = db.get(LoginSession, refresh_hash)
        assert current.refresh_expires_at == first_expiry

    closed = client.delete(f"{ROOT}/auth/session")
    assert closed.status_code == 204
    assert "Max-Age=0" in closed.headers["set-cookie"]
    with Session(client.app.state.engine) as db:
        assert db.get(LoginSession, refresh_hash) is None
    assert client.put(f"{ROOT}/auth/session").status_code == 401


def test_expired_tokens(client, register):
    _, tokens = register()
    with Session(client.app.state.engine) as db:
        session = db.scalar(select(LoginSession))
        session.access_expires_at = now_utc() - timedelta(seconds=1)
        session.refresh_expires_at = now_utc() - timedelta(seconds=1)
        db.commit()

    assert (
        client.get(
            f"{ROOT}/users/me", headers=bearer(tokens["access_token"])
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"{ROOT}/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        ).status_code
        == 401
    )


def test_change_password_revokes_all_sessions(client, register):
    user, first = register()
    second = client.post(
        f"{ROOT}/auth/login",
        json={"login": user["login"], "password": PASSWORD},
    ).json()
    headers = bearer(first["access_token"])
    new_password = "new-test-password"
    path = f"{ROOT}/auth/change-password"
    data = {"current_password": "incorrect", "new_password": new_password}
    assert client.post(path, headers=headers, json=data).status_code == 401
    data["current_password"] = PASSWORD
    assert client.post(path, headers=headers, json=data).status_code == 204
    for tokens in (first, second):
        assert (
            client.get(
                f"{ROOT}/users/me", headers=bearer(tokens["access_token"])
            ).status_code
            == 401
        )
        assert (
            client.post(
                f"{ROOT}/auth/refresh",
                json={"refresh_token": tokens["refresh_token"]},
            ).status_code
            == 401
        )

    login = f"{ROOT}/auth/login"
    assert (
        client.post(
            login, json={"login": user["login"], "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(
            login, json={"login": user["login"], "password": new_password}
        ).status_code
        == 200
    )


def test_invalid_password_is_not_in_validation_response(client):
    password = "secret!"
    result = client.post(
        f"{ROOT}/auth/login", json={"login": "student", "password": password}
    )
    assert result.status_code == 422
    assert password not in result.text
    assert result.json()["detail"][0]["loc"] == ["body", "password"]
