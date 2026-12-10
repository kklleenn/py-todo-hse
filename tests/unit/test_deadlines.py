import asyncio
from datetime import datetime
from unittest.mock import AsyncMock

from app.features.tasks.reminders import CHANNEL, CLOCK_KEY, publish_due


def test_timer_suppresses_duplicate_publications(monkeypatch):
    now = datetime(2026, 12, 4)
    monkeypatch.setattr(
        "app.features.tasks.reminders.due_tasks",
        lambda engine, moment: [("task-id", moment)],
    )
    redis = AsyncMock()
    redis.set.side_effect = [True, True, True, False, False]

    async def fire():
        for _ in range(3):
            await publish_due(redis, None, now)

    asyncio.run(fire())
    assert redis.set.call_args_list[0].args[0] == CLOCK_KEY
    assert redis.set.call_args_list[0].kwargs == {"nx": True, "ex": 10}
    redis.publish.assert_awaited_once_with(CHANNEL, "task-id")
