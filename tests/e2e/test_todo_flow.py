import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_todo_flow_over_http(tmp_path):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    env = os.environ.copy()
    env.update(
        DATABASE_URL=f"sqlite:///{tmp_path / 'e2e.db'}",
        LOGGER_FOLDER=str(tmp_path / "logs"),
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("E2E сервер завершился при запуске")
            try:
                if (
                    httpx.get(
                        f"{base_url}/health", timeout=0.5, trust_env=False
                    ).status_code
                    == 200
                ):
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            raise RuntimeError("E2E сервер не запустился за 10 секунд")

        with httpx.Client(base_url=base_url, trust_env=False) as client:
            registered = client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Анна",
                    "last_name": "Иванова",
                    "login": "e2e-student",
                    "password": "e2e-test-password",
                },
            )
            assert registered.status_code == 201

            session = client.post(
                "/api/v1/auth/session",
                json={
                    "login": "e2e-student",
                    "password": "e2e-test-password",
                    "remember_me": True,
                },
            )
            assert session.status_code == 200
            assert "Max-Age=604800" in session.headers["set-cookie"]
            access_token = session.json()["access_token"]
            headers = {"Authorization": f"Bearer {access_token}"}

            task = client.post(
                "/api/v1/tasks",
                headers=headers,
                json={
                    "title": "Проверить проект",
                    "priority": 2,
                    "reminder_minutes": [120, 60],
                    "due_date": "2027-01-03",
                    "due_time": "18:30",
                },
            )
            assert task.status_code == 201
            task_id = task.json()["id"]
            assert task.json()["due_time"] == "18:30:00"

            listed = client.get(
                "/api/v1/tasks", headers=headers, params={"search": "ПРОЕК"}
            )
            assert listed.status_code == 200
            assert listed.json()["total"] == 1
            assert listed.json()["items"][0]["id"] == task_id

            assert listed.json()["items"][0]["reminder_minutes"] == [120, 60]
            csv = client.get("/api/v1/tasks/export.csv", headers=headers)
            assert "Проверить проект" in csv.text

            completed = client.put(
                f"/api/v1/tasks/{task_id}/status",
                headers=headers,
                json={"completed": True},
            )
            assert completed.status_code == 200
            assert completed.json()["completed"] is True

            restored = client.put("/api/v1/auth/session")
            assert restored.status_code == 200
            refreshed_headers = {
                "Authorization": (f"Bearer {restored.json()['access_token']}")
            }
            assert (
                client.delete(
                    f"/api/v1/tasks/{task_id}", headers=refreshed_headers
                ).status_code
                == 204
            )
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
