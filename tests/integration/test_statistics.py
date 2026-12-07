from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.models import Task
from tests.integration.helpers import category, create_task

PREDICT = "/api/v1/predictions/duration"
STATS = "/api/v1/statistics"


def completed_task(client, headers, title, minutes, category_id=None):
    task = create_task(client, headers, title=title, category_id=category_id)
    with Session(client.app.state.engine) as db:
        row = db.get(Task, UUID(task["id"]))
        row.created_at = datetime(2026, 12, 3, 10)
        row.completed_at = row.created_at + timedelta(minutes=minutes)
        row.completed = True
        db.commit()


def test_prediction_uses_category_median_and_personal_history(
    client, headers, register
):
    cold = client.get(PREDICT, headers=headers).json()
    assert cold == {
        "minutes": None,
        "samples": 0,
        "source": "insufficient_history",
    }
    cat = category(client, headers)
    for count, minutes in enumerate((20, 40, 1000)):
        completed_task(client, headers, str(count), minutes, cat)
    completed_task(client, headers, "Иная задача", 10)
    create_task(client, headers, title="Ещё не выполнена", category_id=cat)

    assert client.get(
        PREDICT, headers=headers, params={"category_id": cat}
    ).json() == {"minutes": 40, "samples": 3, "source": "category"}
    empty_category = category(client, headers, "Работа")
    assert client.get(
        PREDICT, headers=headers, params={"category_id": empty_category}
    ).json() == {"minutes": 30, "samples": 4, "source": "history"}

    _, stranger = register("stranger")
    other = {"Authorization": f"Bearer {stranger['access_token']}"}
    assert client.get(PREDICT, headers=other).json() == cold
    assert (
        client.get(
            PREDICT, headers=other, params={"category_id": cat}
        ).status_code
        == 404
    )


def test_statistics_includes_end_date(client, headers):
    completed_task(client, headers, "Первая", 5)
    result = client.get(
        STATS,
        headers=headers,
        params={"from": "2026-12-03", "to": "2026-12-03"},
    )
    assert result.json() == {
        "tasks_created": 1,
        "tasks_completed": 1,
        "tasks_completed_rate": 100,
    }
    result = client.get(STATS, headers=headers, params={"to": "2026-12-02"})
    assert result.json()["tasks_created"] == 0
    assert (
        client.get(
            STATS,
            headers=headers,
            params={"from": "2026-12-04", "to": "2026-12-03"},
        ).status_code
        == 422
    )
