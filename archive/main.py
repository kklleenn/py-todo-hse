import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.features.backup.schemas import Backup, BackupReceipt


def create_app(database_path: str | None = None, api_key: str | None = None):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.database_path = database_path or os.getenv(
            "ARCHIVE_DB", "./archive.db"
        )
        app.state.key = api_key or os.getenv("ARCHIVE_KEY", "")
        if not app.state.key:
            raise RuntimeError("Укажите ARCHIVE_KEY")
        with closing(sqlite3.connect(app.state.database_path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS backups (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
        yield

    app = FastAPI(title="Архив задач", lifespan=lifespan)

    def verify_key(
        request: Request,
        authorization: Annotated[str, Header()] = "",
    ):
        expected = f"Bearer {request.app.state.key}".encode()
        if not secrets.compare_digest(expected, authorization.encode()):
            raise HTTPException(401, "Неверный ключ архива")

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.post(
        "/v1/owners/{owner_id}/backups",
        status_code=201,
        dependencies=[Depends(verify_key)],
    )
    async def save(
        owner_id: UUID, data: Backup, request: Request
    ) -> BackupReceipt:
        if data.owner_id != owner_id:
            raise HTTPException(422, "Владелец копии не совпадает")
        return await run_in_threadpool(
            save_backup,
            request.app.state.database_path,
            owner_id,
            data,
        )

    @app.get(
        "/v1/owners/{owner_id}/backups/{backup_id}",
        dependencies=[Depends(verify_key)],
    )
    async def load(
        owner_id: UUID, backup_id: UUID, request: Request
    ) -> Backup:
        return await run_in_threadpool(
            load_backup,
            request.app.state.database_path,
            owner_id,
            backup_id,
        )

    return app


def save_backup(path: str, owner_id: UUID, data: Backup) -> BackupReceipt:
    backup_id = uuid4()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO backups VALUES (?, ?, ?)",
            (str(backup_id), str(owner_id), data.model_dump_json()),
        )
    return BackupReceipt(id=backup_id, task_count=len(data.tasks))


def load_backup(path: str, owner_id: UUID, backup_id: UUID) -> Backup:
    with closing(sqlite3.connect(path)) as db:
        row = db.execute(
            "SELECT payload FROM backups WHERE id = ? AND owner_id = ?",
            (str(backup_id), str(owner_id)),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Копия не найдена")
    return Backup.model_validate_json(row[0])


app = create_app()
