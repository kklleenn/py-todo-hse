from uuid import uuid4

import pytest

from tests.integration.helpers import category, create_task

TASKS = "/api/v1/tasks"
CATEGORIES = "/api/v1/categories"


def test_categories_and_crud(client, headers):
    cat = category(client, headers)
    duplicate = client.post(
        CATEGORIES, json={"name": "  УЧЁБА  "}, headers=headers
    )
    assert duplicate.status_code == 409
    assert len(client.get(CATEGORIES, headers=headers).json()) == 1

    task = create_task(
        client,
        headers,
        title="Лабораторная",
        category_id=cat,
        description="Отчёт",
        due_date="2027-01-03",
    )
    assert task["created_at"].endswith("Z")
    path = f"{TASKS}/{task['id']}"
    assert client.get(path, headers=headers).json() == task
    result = client.patch(
        path, headers=headers, json={"title": "Сдать отчёт", "due_date": None}
    )
    assert result.status_code == 200
    assert result.json()["description"] == "Отчёт"
    assert result.json()["due_date"] is None
    assert result.json()["category_id"] == cat

    category_path = f"{CATEGORIES}/{cat}"
    change = client.patch(
        category_path, headers=headers, json={"name": "Лабораторные"}
    )
    assert change.json()["name"] == "Лабораторные"
    assert client.delete(category_path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).json()["category_id"] is None
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404


def test_filter_pagination_sort_and_status(client, headers):
    cat = category(client, headers)
    first = create_task(client, headers, title="Первая", priority=3)
    second = create_task(
        client, headers, title="Вторая", due_date="2027-01-02", category_id=cat
    )
    third = create_task(
        client, headers, title="Третья", due_date="2027-01-01", category_id=cat
    )
    status_url = f"{TASKS}/{third['id']}/status"
    marked = client.put(status_url, json={"completed": True}, headers=headers)
    assert marked.status_code == 200
    assert marked.json()["completed_at"] >= third["created_at"]
    repeated = client.put(
        status_url, json={"completed": True}, headers=headers
    )
    assert repeated.json()["completed_at"] == marked.json()["completed_at"]

    def list_tasks(**filters):
        result = client.get(TASKS, headers=headers, params=filters)
        assert result.status_code == 200, result.text
        return result.json()

    assert list_tasks(sort="priority")["items"][0]["id"] == first["id"]
    ordered = list_tasks(sort="due", limit=1, offset=1)
    assert ordered["items"][0]["id"] == second["id"]
    assert ordered["total"] == 3
    assert list_tasks(sort="due")["items"][-1]["id"] == first["id"]
    filtered = list_tasks(completed=True, category_id=cat)
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == third["id"]
    reopened = client.put(
        status_url, json={"completed": False}, headers=headers
    )
    assert reopened.json()["completed_at"] is None
    assert list_tasks(completed=True)["total"] == 0


@pytest.mark.parametrize(
    "data",
    [
        {"title": "   "},
        {"title": "Valid", "priority": 0},
        {"title": "Valid", "priority": "3"},
        {"title": "Valid", "due_date": "2027-02-31"},
        {"title": "Valid", "completed": True},
    ],
)
def test_create_validation(client, headers, data):
    result = client.post(TASKS, json=data, headers=headers)
    assert result.status_code == 422
    assert result.json()["detail"][0]["loc"][0] == "body"


def test_invalid_filters_and_patch(client, headers):
    task = create_task(client, headers, title="Проверка")
    path = f"{TASKS}/{task['id']}"
    for data in ({}, {"title": None}, {"priority": None}):
        assert (
            client.patch(path, json=data, headers=headers).status_code == 422
        )
    result = client.put(
        f"{path}/status", json={"completed": "true"}, headers=headers
    )
    assert result.status_code == 422
    for query in ("limit=0", "offset=-1", "sort=unknown", "completed=other"):
        assert (
            client.get(f"{TASKS}?{query}", headers=headers).status_code == 422
        )
    assert client.get(f"{TASKS}/invalid", headers=headers).status_code == 422
    assert client.get(f"{TASKS}/{uuid4()}", headers=headers).status_code == 404


def test_ownership(client, headers, register):
    _, stranger = register("stranger")
    other = {"Authorization": f"Bearer {stranger['access_token']}"}
    cat = category(client, headers)
    task = create_task(client, headers, title="Личное", category_id=cat)
    path = f"{TASKS}/{task['id']}"
    assert client.get(TASKS).status_code == 401
    assert client.get(TASKS, headers=other).json()["total"] == 0
    assert client.get(CATEGORIES, headers=other).json() == []
    assert client.get(path, headers=other).status_code == 404
    assert (
        client.patch(path, json={"title": "Чужая"}, headers=other).status_code
        == 404
    )
    assert (
        client.put(
            f"{path}/status", json={"completed": True}, headers=other
        ).status_code
        == 404
    )
    assert client.delete(path, headers=other).status_code == 404
    assert (
        client.delete(f"{CATEGORIES}/{cat}", headers=other).status_code == 404
    )
    assert (
        client.post(
            TASKS,
            json={"title": "Чужая категория", "category_id": cat},
            headers=other,
        ).status_code
        == 404
    )


def test_deadline_time_and_day_only_order(client, headers):
    day = "2027-01-03"
    day_only = create_task(client, headers, title="До конца дня", due_date=day)
    late = create_task(
        client, headers, title="Вечером", due_date=day, due_time="18:30"
    )
    early = create_task(
        client, headers, title="Утром", due_date=day, due_time="09:15"
    )
    result = client.get(TASKS, headers=headers, params={"sort": "due"})
    assert [row["id"] for row in result.json()["items"]] == [
        early["id"],
        late["id"],
        day_only["id"],
    ]

    path = f"{TASKS}/{early['id']}"
    updated = client.patch(path, headers=headers, json={"due_time": "12:45"})
    assert updated.json()["due_time"] == "12:45:00"
    assert updated.json()["due_date"] == day
    cleared = client.patch(path, headers=headers, json={"due_date": None})
    assert cleared.json()["due_date"] is None
    assert cleared.json()["due_time"] is None
    invalid = client.patch(path, headers=headers, json={"due_time": "08:00"})
    assert invalid.status_code == 422


@pytest.mark.parametrize(
    "fields",
    [
        {"due_time": "18:30"},
        {"due_date": "2027-01-03", "due_time": "18:30+05:00"},
        {"due_date": "2027-01-03", "due_time": "18:30:15"},
        {"due_date": "2027-01-03", "due_time": 30},
    ],
)
def test_deadline_validation(client, headers, fields):
    response = client.post(
        TASKS, headers=headers, json={"title": "Срок", **fields}
    )
    assert response.status_code == 422
