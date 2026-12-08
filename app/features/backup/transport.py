import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from starlette.concurrency import run_in_threadpool

from app.core.database import DB
from app.features.backup.cache import BackupCache
from app.features.backup.repository import ArchiveClient
from app.features.backup.schemas import Backup, BackupReceipt
from app.features.backup.service import save_backup
from app.features.tasks.repository import TasksRepository
from app.features.users.transport import CurrentUser

router = APIRouter(tags=["Внешний архив"])
logger = logging.getLogger("uvicorn.error")


def get_archive(request: Request) -> ArchiveClient:
    settings = request.app.state.settings
    return ArchiveClient(settings.archive_url, settings.archive_key)


def get_cache(request: Request) -> BackupCache:
    return BackupCache(request.app.state.redis)


Archive = Annotated[ArchiveClient, Depends(get_archive)]
Cache = Annotated[BackupCache, Depends(get_cache)]


def log_backup(backup_id: UUID, task_count: int) -> None:
    logger.info("Копия сохранена: %s, задач: %d", backup_id, task_count)


@router.post("/backups", status_code=201)
async def create_backup(
    db: DB,
    user: CurrentUser,
    archive: Archive,
    background_tasks: BackgroundTasks,
) -> BackupReceipt:
    receipt = await run_in_threadpool(
        save_backup, TasksRepository(db, user.id), archive
    )
    background_tasks.add_task(log_backup, receipt.id, receipt.task_count)
    return receipt


@router.get("/backups/{backup_id}")
async def get_backup(
    backup_id: UUID, user: CurrentUser, archive: Archive, cache: Cache
) -> Backup:
    return await run_in_threadpool(
        cache.load, user.id, backup_id, archive.load
    )
