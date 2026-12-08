import httpx
from pydantic import ValidationError

from app.core.errors import AppError
from app.features.backup.schemas import Backup, BackupReceipt


class ArchiveClient:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url
        self.api_key = api_key

    def request(self, method, owner_id, path="", **kwargs):
        if not self.base_url or not self.api_key:
            raise AppError(503, "Подключение к архиву не настроено")
        try:
            response = httpx.request(
                method,
                f"{self.base_url}/v1/owners/{owner_id}/backups{path}",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=5,
                trust_env=False,
                **kwargs,
            )
            if response.status_code == 404:
                raise AppError(404, "Копия не найдена")
            response.raise_for_status()
            return response.content
        except httpx.TimeoutException as error:
            raise AppError(504, "Архив не ответил вовремя") from error
        except httpx.HTTPError as error:
            raise AppError(502, "Внешний архив недоступен") from error

    def save(self, data: Backup) -> BackupReceipt:
        result = self.request(
            "POST", data.owner_id, json=data.model_dump(mode="json")
        )
        try:
            receipt = BackupReceipt.model_validate_json(result)
            if receipt.task_count != len(data.tasks):
                raise ValueError("Неверное количество задач")
            return receipt
        except (ValidationError, ValueError) as error:
            raise AppError(502, "Архив вернул неверный ответ") from error

    def load(self, owner_id, backup_id) -> Backup:
        result = self.request("GET", owner_id, f"/{backup_id}")
        try:
            backup = Backup.model_validate_json(result)
            if backup.owner_id != owner_id:
                raise ValueError("Неверный владелец")
            return backup
        except (ValidationError, ValueError) as error:
            raise AppError(502, "Архив вернул неверный ответ") from error
