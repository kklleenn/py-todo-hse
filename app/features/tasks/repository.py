from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.domain import SortOrder
from app.core.errors import AppError
from app.core.models import Category, Task
from app.features.tasks.schemas import TaskQuery


class TasksRepository:
    def __init__(self, db: Session, owner_id: UUID):
        self.db = db
        self.owner_id = owner_id

    def tasks(self):
        return select(Task).where(Task.owner_id == self.owner_id)

    def category(self, category_id: UUID):
        return self.db.scalar(
            select(Category).where(
                Category.id == category_id,
                Category.owner_id == self.owner_id,
            )
        )

    def categories(self):
        return self.db.scalars(
            select(Category)
            .where(Category.owner_id == self.owner_id)
            .order_by(Category.name_key)
        ).all()

    def save_category(self, category: Category):
        self.db.add(category)
        try:
            self.db.commit()
        except IntegrityError as error:
            self.db.rollback()
            raise AppError(409, "Категория уже существует") from error

    def task(self, task_id: UUID):
        return self.db.scalar(self.tasks().where(Task.id == task_id))

    def upcoming(self, day):
        return self.db.scalars(
            self.tasks().where(
                Task.completed.is_(False),
                Task.due_date.between(day, day + timedelta(days=1)),
                Task.reminders.any(),
            )
        )

    def all_tasks(self):
        return self.db.scalars(self.tasks().order_by(Task.created_at.desc()))

    def page(self, query: TaskQuery):
        statement = self.tasks()
        search = query.search.strip().lower()
        if search:
            statement = statement.where(
                func.lower(Task.title).contains(search, autoescape=True)
                | func.lower(Task.description).contains(
                    search, autoescape=True
                )
            )
        if query.completed is not None:
            statement = statement.where(Task.completed == query.completed)
        if query.category_id is not None:
            statement = statement.where(Task.category_id == query.category_id)

        total = self.db.scalar(
            select(func.count()).select_from(statement.subquery())
        )
        if query.sort == SortOrder.PRIORITY:
            statement = statement.order_by(Task.priority.desc())
        elif query.sort == SortOrder.DUE:
            statement = statement.order_by(
                Task.due_date.asc().nulls_last(),
                Task.due_time.asc().nulls_last(),
            )
        rows = self.db.scalars(
            statement.order_by(Task.created_at.desc(), Task.id)
            .offset(query.offset)
            .limit(query.limit)
        ).all()
        return rows, total

    def save_task(self, task: Task):
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)

    def delete(self, obj: Task | Category):
        self.db.delete(obj)
        self.db.commit()
