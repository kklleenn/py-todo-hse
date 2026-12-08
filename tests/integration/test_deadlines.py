import asyncio
import os
from datetime import datetime, timedelta

import pytest
from redis.asyncio import Redis

from app.features.tasks.reminders import CHANNEL, publish_due
from tests.integration.helpers import create_task


def test_deadline_events_use_redis_timer(client, headers):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Для проверки нужен отдельный TEST_REDIS_URL")

    now = datetime(2026, 12, 4)
    overdue = create_task(client, headers, title="Срок", due_date="2026-12-03")
    create_task(client, headers, title="Позже", due_date="2026-12-04")
    finished = create_task(
        client, headers, title="Готово", due_date="2026-12-03"
    )
    client.put(
        f"/api/v1/tasks/{finished['id']}/status",
        headers=headers,
        json={"completed": True},
    )

    async def check():
        async with Redis.from_url(url, decode_responses=True) as redis:
            async with redis.pubsub() as subscriber:
                await subscriber.subscribe(CHANNEL)
                await subscriber.get_message(timeout=2)
                engine = client.app.state.engine
                await publish_due(redis, engine, now)
                event = await subscriber.get_message(timeout=2)
                assert event["data"] == overdue["id"]
                await publish_due(redis, engine, now + timedelta(seconds=1))
                assert await subscriber.get_message(timeout=0.1) is None

    asyncio.run(check())
