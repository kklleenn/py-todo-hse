import logging
from collections.abc import Callable
from uuid import UUID

from pydantic import ValidationError
from redis import Redis
from redis.exceptions import RedisError

from app.features.backup.schemas import Backup

logger = logging.getLogger(__name__)
CACHE_TTL = 60


class BackupCache:
    def __init__(self, client: Redis | None):
        self.client = client

    def load(
        self,
        owner_id: UUID,
        backup_id: UUID,
        fetch: Callable[[UUID, UUID], Backup],
    ) -> Backup:
        if self.client is None:
            return fetch(owner_id, backup_id)
        key = f"py-todo:backup:{owner_id}:{backup_id}"
        try:
            raw = self.client.get(key)
        except RedisError:
            logger.warning("Архивный кеш недоступен")
            return fetch(owner_id, backup_id)
        if raw is not None:
            try:
                backup = Backup.model_validate_json(raw)
                if backup.owner_id == owner_id:
                    return backup
            except ValidationError:
                logger.warning("Запись в архивном кеше повреждена")

        backup = fetch(owner_id, backup_id)
        try:
            self.client.set(key, backup.model_dump_json(), ex=CACHE_TTL)
        except RedisError:
            logger.warning("Не удалось записать копию в кеш")
        return backup
