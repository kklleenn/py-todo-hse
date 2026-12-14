import csv
from datetime import datetime, timedelta
from io import StringIO
from uuid import UUID

from app.core.domain import now_utc
from app.core.errors import AppError
from app.core.models import Category, Task
from app.features.tasks.repository import TasksRepository
from app.features.tasks.schemas import CategoryInput, TaskInput, TaskPatch


class TasksService:
    def __init__(self, repository: TasksRepository):
        self.repository = repository

    def category(self, category_id: UUID):
        category = self.repository.category(category_id)
        if category is None:
            raise AppError(404, "Категория не найдена")
        return category

    def create_category(self, data: CategoryInput):
        category = Category(
            name=data.name,
            name_key=data.name.casefold(),
            owner_id=self.repository.owner_id,
        )
        self.repository.save_category(category)
        return category

    def rename_category(self, category_id: UUID, data: CategoryInput):
        category = self.category(category_id)
        category.name = data.name
        category.name_key = data.name.casefold()
        self.repository.save_category(category)
        return category

    def task(self, task_id: UUID):
        task = self.repository.task(task_id)
        if task is None:
            raise AppError(404, "Задача не найдена")
        return task

    def create_task(self, data: TaskInput):
        if data.category_id is not None:
            self.category(data.category_id)
        task = Task(
            **data.model_dump(),
            owner_id=self.repository.owner_id,
            created_at=now_utc(),
            completed=False,
        )
        self.repository.save_task(task)
        return task

    def patch_task(self, task_id: UUID, data: TaskPatch):
        task = self.task(task_id)
        if data.category_id is not None:
            self.category(data.category_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("due_time") is not None:
            if changes.get("due_date", task.due_date) is None:
                raise AppError(422, "Укажите дату срока вместе со временем")
        if "due_date" in changes and changes["due_date"] is None:
            changes["due_time"] = None
        if changes.get("due_time", task.due_time) is None:
            if changes.get("reminder_minutes"):
                raise AppError(422, "Для напоминаний укажите дату и время")
            changes["reminder_minutes"] = []
        for field, value in changes.items():
            setattr(task, field, value)
        self.repository.save_task(task)
        return task

    def active_reminders(self, now: datetime):
        alerts = []
        for task in self.repository.upcoming(now.date()):
            deadline = datetime.combine(task.due_date, task.due_time)
            remaining = deadline - now
            # При входе показываем только последнее актуальное напоминание.
            for minutes in reversed(task.reminder_minutes):
                if timedelta() < remaining <= timedelta(minutes=minutes):
                    alerts.append(
                        dict(
                            id=task.id,
                            title=task.title,
                            deadline=deadline,
                            minutes=minutes,
                        )
                    )
                    break
        return alerts

    def export_csv(self):
        categories = {c.id: c.name for c in self.repository.categories()}
        output = StringIO()
        writer = csv.writer(output, delimiter=";")
        writer.writerow(
            [
                "Название",
                "Описание",
                "Категория",
                "Приоритет",
                "Дата",
                "Время",
                "Выполнена",
            ]
        )
        for task in self.repository.all_tasks():
            writer.writerow(
                [
                    csv_text(task.title),
                    csv_text(task.description),
                    csv_text(categories.get(task.category_id)),
                    task.priority,
                    task.due_date,
                    task.due_time,
                    "Да" if task.completed else "Нет",
                ]
            )
        return output.getvalue().encode("utf-8-sig")

    def set_status(self, task_id: UUID, completed: bool):
        task = self.task(task_id)
        if task.completed != completed:
            task.completed = completed
            task.completed_at = (
                max(now_utc(), task.created_at) if completed else None
            )
            self.repository.save_task(task)
        return task


def csv_text(value: str | None):
    # Табличные редакторы могут принять пользовательский текст за формулу.
    if value and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
