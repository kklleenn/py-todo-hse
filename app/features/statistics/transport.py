from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from starlette.concurrency import run_in_threadpool

from app.core.database import DB
from app.features.statistics.repository import StatisticsRepository
from app.features.statistics.service import (
    Estimate,
    Statistics,
    predict,
    summarize,
)
from app.features.users.transport import CurrentUser

router = APIRouter(tags=["Статистика и прогноз"])


@router.get("/statistics")
async def statistics(
    db: DB,
    user: CurrentUser,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> Statistics:
    return await run_in_threadpool(
        summarize, StatisticsRepository(db, user.id), start, end
    )


@router.get("/predictions/duration")
async def estimate(
    db: DB, user: CurrentUser, category_id: UUID | None = None
) -> Estimate:
    return await run_in_threadpool(
        predict, StatisticsRepository(db, user.id), category_id
    )
