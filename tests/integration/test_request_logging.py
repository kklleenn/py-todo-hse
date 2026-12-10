import json
from uuid import UUID

from app.core.request_logging import PREVIEW_LIMIT


def records(client):
    handler = client.app.state.http_log.handlers[0]
    with open(handler.baseFilename, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def test_exchange_and_request_id(client, headers):
    request_headers = headers | {"X-Request-ID": "demo-trace"}
    created = client.post(
        "/api/v1/tasks",
        json={"title": "Проверить журнал", "priority": 2},
        headers=request_headers,
    )
    assert created.status_code == 201
    assert created.headers["X-Request-ID"] == "demo-trace"
    event = records(client)[-1]
    assert event["request_id"] == "demo-trace"
    assert event["url"] == "/api/v1/tasks"
    assert event["method"] == "POST"
    assert event["status_code"] == 201
    assert event["latency_ms"] >= 0
    assert event["request"]["body"]["title"] == "Проверить журнал"
    assert event["response"]["body"]["id"] == created.json()["id"]


def test_secrets_and_oversized_payload(client, headers):
    client.post(
        "/api/v1/auth/login",
        json={"login": "student", "password": "example-test-password"},
    )
    auth = records(client)[-1]
    assert auth["status_code"] == 200
    assert auth["request"]["body"] == auth["response"]["body"] == "[скрыто]"

    invalid = client.post(
        "/api/v1/tasks?access_token=secret-query",
        json={"title": "Проверка", "api_key": "secret-body"},
        headers=headers,
    )
    assert invalid.status_code == 422
    records_json = json.dumps(records(client))
    for value in ("example-test-password", "secret-query", "secret-body"):
        assert value not in records_json
    assert headers["Authorization"].split()[-1] not in records_json

    large = client.post(
        "/api/v1/tasks",
        json={"title": "x" * (PREVIEW_LIMIT + 10)},
        headers=headers,
    )
    assert large.status_code == 422
    event = records(client)[-1]
    assert event["request"]["body_bytes"] > PREVIEW_LIMIT
    assert event["request"]["body"].startswith("[превышен лимит")


def test_generated_id_on_404_and_500(client):
    @client.app.get("/test-logging-error")
    def fail():
        raise RuntimeError("private diagnostic")

    response = client.get("/not-found", headers={"X-Request-ID": "bad id"})
    assert response.status_code == 404
    assert UUID(response.headers["X-Request-ID"]).version == 4
    response = client.get("/test-logging-error")
    assert response.status_code == 500
    event = records(client)[-1]
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert event["status_code"] == 500
    assert event["error_type"] == "RuntimeError"
    assert "private diagnostic" not in json.dumps(event)
