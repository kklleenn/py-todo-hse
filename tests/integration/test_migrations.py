from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.database import make_engine


def test_upgrade_downgrade_and_model_parity(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    engine = make_engine(url)
    try:
        command.upgrade(config, "head")
        assert "tasks" in inspect(engine).get_table_names()
        assert "due_time" in {
            column["name"] for column in inspect(engine).get_columns("tasks")
        }
        command.check(config)
        command.downgrade(config, "base")
        assert "tasks" not in inspect(engine).get_table_names()
        command.upgrade(config, "head")
        assert "categories" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
