import asyncio
import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.models import Task

CHANNEL = "py-todo:task-due"
CLOCK_KEY = "py-todo:deadline-clock"
INTERVAL = 10
LOOKBACK = timedelta(minutes=2)
logger = logging.getLogger("uvicorn.error")


def due_tasks(engine: Engine, now: datetime):
    since = now - LOOKBACK
    # Срок без часа заканчивается в полночь после указанной даты.
    with Session(engine) as db:
        rows = db.execute(
            select(Task.id, Task.due_date, Task.due_time).where(
                Task.completed.is_(False),
                Task.due_date.between(
                    since.date() - timedelta(days=1), now.date()
                ),
            )
        )
        for task_id, day, hour in rows:
            deadline = datetime.combine(day, hour or time.min)
            if hour is None:
                if day >= now.date():
                    continue
                deadline += timedelta(days=1)
            if since < deadline <= now:
                yield task_id, deadline


async def publish_due(redis: Redis, engine: Engine, now: datetime):
    if not await redis.set(CLOCK_KEY, "1", nx=True, ex=INTERVAL):
        return
    tasks = await run_in_threadpool(lambda: list(due_tasks(engine, now)))
    for task_id, deadline in tasks:
        key = f"py-todo:deadline:{task_id}:{deadline.isoformat()}"
        if await redis.set(
            key, "1", nx=True, ex=int(LOOKBACK.total_seconds())
        ):
            await redis.publish(CHANNEL, str(task_id))


async def watch_deadlines(redis: Redis, engine: Engine, timezone: ZoneInfo):
    while True:
        try:
            async with redis.pubsub() as subscriber:
                await subscriber.subscribe(CHANNEL)
                while True:
                    message = await subscriber.get_message(timeout=1)
                    if message and message["type"] == "message":
                        logger.info("Истёк срок задачи %s", message["data"])
                    now = datetime.now(timezone).replace(tzinfo=None)
                    await publish_due(redis, engine, now)
        except (RedisError, SQLAlchemyError):
            logger.warning("Проверка сроков временно недоступна")
            await asyncio.sleep(INTERVAL)
