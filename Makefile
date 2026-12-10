.DEFAULT_GOAL := help

.PHONY: env-up env-down env-cleanup migrate-up todo-run todo-stop demo ps lint test coverage help

env-up:
	@docker compose up --wait py-postgres py-port-forwarder

env-down:
	@docker compose down py-postgres py-port-forwarder

env-cleanup:
	@printf "Очистить все volume файлы окружения? ОПАСНОСТЬ утери данных (задачи и пользователи). [y/N]: "; \
	read -r ans; \
	if [ "$$ans" = "y" ]; then \
		docker compose down --volumes --rmi local --remove-orphans && \
		echo "Файлы окружения очищены"; \
	else \
		echo "Очистка окружения отменена"; \
	fi

migrate-up: env-up
	@docker compose run --rm --build --no-deps py-todo alembic upgrade head

todo-run:
	@docker compose up --build --wait

todo-stop:
	@docker compose stop

ps:
	@docker compose ps

lint:
	@ruff check .
	@ruff format --check .

test:
	@python -m pytest -q

coverage:
	@python -m pytest -q --cov=app --cov=archive --cov-report=term-missing --cov-fail-under=90

demo:
	@docker compose exec -T py-todo python -m app.demo

help:
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)