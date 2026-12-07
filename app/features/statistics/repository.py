from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select

from app.core.models import Task
from app.features.tasks.repository import TasksRepository


class StatisticsRepository(TasksRepository):
    def counts(self, start: datetime | None, end: datetime | None):
        tasks = self.tasks()
        if start is not None:
            tasks = tasks.where(Task.created_at >= start)
        if end is not None:
            tasks = tasks.where(Task.created_at < end)
        rows = tasks.subquery()
        return self.db.execute(
            select(func.count(), func.count(rows.c.completed_at)).select_from(
                rows
            )
        ).one()

    def recent_completed(self, category_id: UUID | None):
        query = self.tasks().where(Task.completed.is_(True))
        if category_id is not None:
            query = query.where(Task.category_id == category_id)
        return self.db.scalars(
            query.order_by(Task.completed_at.desc(), Task.id).limit(30)
        ).all()
