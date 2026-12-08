from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError

from app.features.backup.schemas import Backup
from tests.integration.helpers import create_task


class MemoryRedis:
    def __init__(self):
        self.items = {}

    def get(self, key):
        return self.items.get(key)

    def set(self, key, value, *, ex):
        assert ex == 60
        self.items[key] = value


def test_archive_cache_reuses_snapshot(client, headers, register, monkeypatch):
    user, tokens = register("cache-user")
    own_headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    task = create_task(client, own_headers, title="Архивная задача")
    backup = Backup.model_validate(
        {
            "owner_id": user["id"],
            "created_at": task["created_at"],
            "categories": [],
            "tasks": [task],
        }
    )
    backup_id = uuid4()
    backend = MemoryRedis()
    client.app.state.redis = backend
    calls = []

    def load(_, owner_id, received_id):
        from app.core.errors import AppError

        calls.append(owner_id)
        if str(owner_id) != user["id"]:
            raise AppError(404, "Копия не найдена")
        assert received_id == backup_id
        return backup

    monkeypatch.setattr(
        "app.features.backup.repository.ArchiveClient.load", load
    )
    url = f"/api/v1/backups/{backup_id}"
    assert client.get(url, headers=own_headers).status_code == 200
    assert client.get(url, headers=own_headers).status_code == 200
    assert len(calls) == 1
    assert len(backend.items) == 1
    assert client.get(url, headers=headers).status_code == 404
    assert len(calls) == 2

    key = next(iter(backend.items))
    backend.items[key] = "invalid"
    assert client.get(url, headers=own_headers).status_code == 200
    assert len(calls) == 3
    assert backend.items[key] != "invalid"


def test_archive_remains_available_when_redis_fails(
    client, headers, monkeypatch
):
    class OfflineRedis:
        def get(self, key):
            raise ConnectionError("offline")

        def set(self, key, value, *, ex):
            pytest.fail("Повторная попытка обратиться к недоступному кешу")

    client.app.state.redis = OfflineRedis()

    def load(_, owner_id, backup_id):
        return Backup.model_validate(
            {
                "owner_id": owner_id,
                "created_at": "2026-12-03T11:00:00Z",
                "categories": [],
                "tasks": [],
            }
        )

    monkeypatch.setattr(
        "app.features.backup.repository.ArchiveClient.load", load
    )
    response = client.get(f"/api/v1/backups/{uuid4()}", headers=headers)
    assert response.status_code == 200
    assert response.json()["tasks"] == []
