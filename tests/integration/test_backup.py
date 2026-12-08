from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from archive.main import create_app
from tests.integration.helpers import category, create_task

BACKUPS = "/api/v1/backups"


def test_backup_round_trip(client, headers, register, tmp_path, monkeypatch):
    archive = create_app(str(tmp_path / "archive.db"), api_key="test-key")
    with TestClient(archive) as external:
        assert external.get("/health").status_code == 200
        assert (
            external.get(f"/v1/owners/{uuid4()}/backups/{uuid4()}").status_code
            == 401
        )

        def send(method, url, *, headers, timeout, trust_env, **kwargs):
            assert url.startswith("https://archive.test/v1/")
            return external.request(
                method, httpx.URL(url).path, headers=headers, **kwargs
            )

        monkeypatch.setattr(
            "app.features.backup.repository.httpx.request", send
        )
        cat = category(client, headers)
        task = create_task(client, headers, title="В архив", category_id=cat)
        saved = client.post(BACKUPS, headers=headers)
        assert saved.status_code == 201, saved.text
        assert saved.json()["task_count"] == 1
        path = f"{BACKUPS}/{saved.json()['id']}"

    # Новый экземпляр внешнего сервиса читает копию с диска.
    with TestClient(archive) as external:
        result = client.get(path, headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()["tasks"] == [task]
        assert result.json()["categories"][0]["id"] == cat

        _, tokens = register("stranger")
        other = {"Authorization": f"Bearer {tokens['access_token']}"}
        assert client.get(path, headers=other).status_code == 404


@pytest.mark.parametrize(
    ("exception", "expected"),
    [(httpx.ReadTimeout, 504), (httpx.ConnectError, 502)],
)
def test_archive_unavailable(
    client, headers, monkeypatch, exception, expected
):
    def fail(*args, **kwargs):
        raise exception("archive error")

    monkeypatch.setattr("app.features.backup.repository.httpx.request", fail)
    assert client.post(BACKUPS, headers=headers).status_code == expected
    assert client.get("/api/v1/tasks", headers=headers).status_code == 200


def test_backup_disabled(client, headers):
    client.app.state.settings = Settings()
    assert client.post(BACKUPS, headers=headers).status_code == 503
