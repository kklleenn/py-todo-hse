import csv
from datetime import datetime
from io import StringIO
from zoneinfo import ZoneInfo

from tests.integration.helpers import TASKS, category, create_task


def test_search_and_export(client, headers, register):
    _, tokens = register("other")
    other = {"Authorization": f"Bearer {tokens['access_token']}"}
    create_task(client, other, title="План другого пользователя")
    group = category(client, headers)
    create_task(client, headers, title="План", category_id=group)
    create_task(client, headers, title="=1+1", description="Мой; план 5%")
    create_task(client, headers, title="Письмо")

    def search(value, **filters):
        return client.get(
            TASKS, headers=headers, params={"search": value, **filters}
        ).json()

    assert search("п")["total"] == 3
    assert search("ПЛ", limit=1, offset=1)["total"] == 2
    assert search("пл", category_id=group)["total"] == 1
    assert search("%")["total"] == 1
    assert search("_")["total"] == 0

    url = TASKS + "/export.csv"
    assert client.get(url).status_code == 401
    result = client.get(url, headers=headers)
    assert result.headers["content-type"].startswith("text/csv")
    rows = list(
        csv.reader(StringIO(result.content.decode("utf-8-sig")), delimiter=";")
    )
    assert len(rows) == 4
    assert ["План", "", "Учёба"] in [row[:3] for row in rows]
    assert ["'=1+1", "Мой; план 5%"] in [row[:2] for row in rows]


def test_reminders(client, headers, register, monkeypatch):
    class Clock(datetime):
        hour = 9

        @classmethod
        def now(cls, tz):
            assert isinstance(tz, ZoneInfo)
            return datetime(2030, 1, 1, cls.hour, tzinfo=tz)

    monkeypatch.setattr("app.features.tasks.transport.datetime", Clock)
    url = TASKS + "/reminders"
    assert client.get(url).status_code == 401
    task = create_task(
        client,
        headers,
        title="Встреча",
        due_date="2030-01-01",
        due_time="12:00",
        reminder_minutes=[60, 120],
    )
    path = TASKS + "/" + task["id"]

    def alerts():
        return client.get(url, headers=headers).json()

    assert alerts() == []
    Clock.hour = 10
    assert alerts()[0]["minutes"] == 120
    _, tokens = register("other")
    other = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get(url, headers=other).json() == []
    Clock.hour = 11
    assert [a["minutes"] for a in alerts()] == [60]
    response = client.patch(
        path, headers=headers, json={"reminder_minutes": [15, 60]}
    )
    assert response.json()["reminder_minutes"] == [60, 15]
    Clock.hour = 12
    assert alerts() == []
    Clock.hour = 11
    client.put(path + "/status", headers=headers, json={"completed": True})
    assert alerts() == []
    assert (
        client.patch(path, headers=headers, json={"due_time": None}).json()[
            "reminder_minutes"
        ]
        == []
    )
    assert (
        client.patch(
            path, headers=headers, json={"reminder_minutes": [10]}
        ).status_code
        == 422
    )


def test_invalid_reminders(client, headers):
    data = {"title": "Срок", "reminder_minutes": [60]}
    assert client.post(TASKS, headers=headers, json=data).status_code == 422
    data.update(due_date="2030-01-01", due_time="15:00")
    for values in ([0], [1441], [True], [5, 5], list(range(1, 10))):
        data["reminder_minutes"] = values
        assert (
            client.post(TASKS, headers=headers, json=data).status_code == 422
        )
