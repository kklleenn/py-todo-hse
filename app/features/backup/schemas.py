from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.tasks.schemas import CategoryView, TaskView

MAX_TASKS = 500


class Backup(BaseModel):
    owner_id: UUID
    created_at: datetime
    categories: list[CategoryView]
    tasks: Annotated[list[TaskView], Field(max_length=MAX_TASKS)]


class BackupReceipt(BaseModel):
    id: UUID
    task_count: int
