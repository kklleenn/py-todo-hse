TASKS = "/api/v1/tasks"
CATEGORIES = "/api/v1/categories"


def create_task(client, headers, **values):
    response = client.post(TASKS, json=values, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def category(client, headers, name="Учёба"):
    result = client.post(CATEGORIES, json={"name": name}, headers=headers)
    assert result.status_code == 201, result.text
    return result.json()["id"]
