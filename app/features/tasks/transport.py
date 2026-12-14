from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.core.database import DB
from app.features.tasks.repository import TasksRepository
from app.features.tasks.schemas import (
    CategoryInput,
    CategoryView,
    ReminderView,
    TaskInput,
    TaskPage,
    TaskPatch,
    TaskQuery,
    TaskStatus,
    TaskView,
)
from app.features.tasks.service import TasksService
from app.features.users.transport import CurrentUser

router = APIRouter(tags=["Задачи и категории"])


def get_tasks_service(db: DB, user: CurrentUser):
    return TasksService(TasksRepository(db, user.id))


Tasks = Annotated[TasksService, Depends(get_tasks_service)]


@router.post("/categories", status_code=201)
async def create_category(data: CategoryInput, service: Tasks) -> CategoryView:
    category = await run_in_threadpool(service.create_category, data)
    return CategoryView.model_validate(category)


@router.get("/categories")
async def list_categories(service: Tasks) -> list[CategoryView]:
    categories = await run_in_threadpool(service.repository.categories)
    return [CategoryView.model_validate(category) for category in categories]


@router.patch("/categories/{category_id}")
async def rename_category(
    category_id: UUID, data: CategoryInput, service: Tasks
) -> CategoryView:
    category = await run_in_threadpool(
        service.rename_category, category_id, data
    )
    return CategoryView.model_validate(category)


@router.delete("/categories/{category_id}", status_code=204)
async def delete_category(category_id: UUID, service: Tasks) -> Response:
    category = await run_in_threadpool(service.category, category_id)
    await run_in_threadpool(service.repository.delete, category)
    return Response(status_code=204)


@router.post("/tasks", status_code=201)
async def create_task(data: TaskInput, service: Tasks) -> TaskView:
    task = await run_in_threadpool(service.create_task, data)
    return TaskView.model_validate(task)


@router.get("/tasks")
async def list_tasks(
    query: Annotated[TaskQuery, Query()], service: Tasks
) -> TaskPage:
    if query.category_id:
        await run_in_threadpool(service.category, query.category_id)
    rows, total = await run_in_threadpool(service.repository.page, query)
    return TaskPage(
        items=[TaskView.model_validate(row) for row in rows],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


@router.get("/tasks/reminders")
async def reminders(request: Request, service: Tasks) -> list[ReminderView]:
    zone = ZoneInfo(request.app.state.settings.deadline_timezone)
    now = datetime.now(zone).replace(tzinfo=None)
    return await run_in_threadpool(service.active_reminders, now)


@router.get(
    "/tasks/export.csv",
    responses={200: {"content": {"text/csv": {}}}},
    response_class=Response,
)
async def export_tasks(service: Tasks) -> Response:
    return Response(
        await run_in_threadpool(service.export_csv),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tasks.csv"'},
    )


@router.get("/tasks/{task_id}")
async def get_task(task_id: UUID, service: Tasks) -> TaskView:
    task = await run_in_threadpool(service.task, task_id)
    return TaskView.model_validate(task)


@router.patch("/tasks/{task_id}")
async def patch_task(
    task_id: UUID, data: TaskPatch, service: Tasks
) -> TaskView:
    task = await run_in_threadpool(service.patch_task, task_id, data)
    return TaskView.model_validate(task)


@router.put("/tasks/{task_id}/status")
async def set_status(
    task_id: UUID, data: TaskStatus, service: Tasks
) -> TaskView:
    task = await run_in_threadpool(service.set_status, task_id, data.completed)
    return TaskView.model_validate(task)


@router.delete("/tasks/{task_id}", status_code=204)
async def delete_task(task_id: UUID, service: Tasks) -> Response:
    task = await run_in_threadpool(service.task, task_id)
    await run_in_threadpool(service.repository.delete, task)
    return Response(status_code=204)
