from datetime import time

import pytest
from pydantic import ValidationError

from app.features.tasks.schemas import TaskInput


def test_task_input_accepts_a_date_and_minute_precision_time():
    task = TaskInput.model_validate(
        {
            "title": "Сдать работу",
            "due_date": "2026-12-10",
            "due_time": "18:30",
        }
    )

    assert task.due_time == time(18, 30)


@pytest.mark.parametrize(
    "data",
    [
        {"title": "Сдать работу", "due_time": "18:30"},
        {
            "title": "Сдать работу",
            "due_date": "2026-12-10",
            "due_time": "18:30:10",
        },
        {
            "title": "Сдать работу",
            "due_date": "2026-12-10",
            "due_time": "not a time",
        },
    ],
)
def test_task_input_rejects_invalid_deadline(data):
    with pytest.raises(ValidationError):
        TaskInput.model_validate(data)
