from datetime import date, datetime, time, timedelta
from statistics import median
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.core.domain import duration_seconds
from app.core.errors import AppError
from app.features.statistics.repository import StatisticsRepository


class Estimate(BaseModel):
    minutes: int | None
    samples: int
    source: Literal["category", "history", "insufficient_history"]


class Statistics(BaseModel):
    tasks_created: int
    tasks_completed: int
    tasks_completed_rate: float


def predict(
    repository: StatisticsRepository, category_id: UUID | None
) -> Estimate:
    source = "history"
    if category_id is not None:
        if repository.category(category_id) is None:
            raise AppError(404, "Категория не найдена")
        rows = repository.recent_completed(category_id)
        if len(rows) >= 3:
            source = "category"
        else:
            rows = repository.recent_completed(None)
    else:
        rows = repository.recent_completed(None)

    if not rows:
        return Estimate(minutes=None, samples=0, source="insufficient_history")
    durations = [
        duration_seconds(task.created_at, task.completed_at)
        for task in rows
        if task.completed_at is not None
    ]
    return Estimate(
        minutes=max(1, round(median(durations) / 60)),
        samples=len(durations),
        source=source,
    )


def summarize(
    repository: StatisticsRepository,
    start: date | None,
    end: date | None,
) -> Statistics:
    if start and end and start > end:
        raise AppError(422, "Дата начала позже даты окончания")
    lower = datetime.combine(start, time.min) if start else None
    upper = None
    if end and end != date.max:
        upper = datetime.combine(end + timedelta(days=1), time.min)
    created, completed = repository.counts(lower, upper)
    return Statistics(
        tasks_created=created,
        tasks_completed=completed,
        tasks_completed_rate=round(100 * completed / created, 1)
        if created
        else 0,
    )
