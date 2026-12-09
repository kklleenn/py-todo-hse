import inspect

from fastapi.routing import APIRoute

from app.features.backup.transport import router as backup_router
from app.features.statistics.transport import router as statistics_router
from app.features.tasks.transport import router as tasks_router
from app.features.users.transport import router as users_router
from app.features.web.transport import router as web_router
from app.main import app
from archive.main import create_app


def test_health_and_web(client):
    assert "Список дел" in client.get("/").text
    assert client.get("/assets/style.css").status_code == 200
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/docs").status_code == 200
    assert "/api/v1/tasks" in client.get("/openapi.json").json()["paths"]


def test_http_endpoints_are_asynchronous():
    archive = create_app(database_path=":memory:", api_key="test-key")
    endpoints = [
        route.endpoint
        for router in (
            users_router,
            tasks_router,
            statistics_router,
            backup_router,
            web_router,
        )
        for route in router.routes
        if isinstance(route, APIRoute)
    ]
    for application in (app, archive):
        endpoints.extend(
            route.endpoint
            for route in application.routes
            if isinstance(route, APIRoute)
        )
    assert endpoints
    assert all(inspect.iscoroutinefunction(endpoint) for endpoint in endpoints)
