import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

PASSWORD = "example-test-password"


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'todo.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    settings = Settings(
        database_url=url,
        logger_folder=str(tmp_path / "logs"),
        archive_url="https://archive.test",
        archive_key="test-key",
    )
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def register(client):
    def create_account(login="student"):
        data = {
            "first_name": "Анна",
            "last_name": "Иванова",
            "login": login,
            "password": PASSWORD,
        }
        result = client.post("/api/v1/auth/register", json=data)
        assert result.status_code == 201, result.text
        access = client.post(
            "/api/v1/auth/login",
            json={"login": login, "password": PASSWORD},
        )
        assert access.status_code == 200, access.text
        return result.json(), access.json()

    return create_account


@pytest.fixture
def headers(register):
    _, tokens = register()
    return {"Authorization": f"Bearer {tokens['access_token']}"}
