from datetime import UTC, datetime

from app.core.errors import AppError
from app.core.models import Task
from app.features.backup.repository import ArchiveClient
from app.features.backup.schemas import MAX_TASKS, Backup, BackupReceipt
from app.features.tasks.repository import TasksRepository
from app.features.tasks.schemas import CategoryView, TaskView


def save_backup(
    repository: TasksRepository, archive: ArchiveClient
) -> BackupReceipt:
    statement = repository.tasks().order_by(Task.id).limit(MAX_TASKS + 1)
    tasks = repository.db.scalars(statement).all()
    if len(tasks) > MAX_TASKS:
        raise AppError(413, f"В копию помещается до {MAX_TASKS} задач")
    data = Backup(
        owner_id=repository.owner_id,
        created_at=datetime.now(UTC),
        categories=[
            CategoryView.model_validate(row) for row in repository.categories()
        ],
        tasks=[TaskView.model_validate(row) for row in tasks],
    )
    return archive.save(data)
