import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./todo.db"
    archive_url: str = ""
    archive_key: str = ""
    redis_url: str = ""
    deadline_timezone: str = "Asia/Yekaterinburg"
    logger_folder: str = "out/logs"

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            archive_url=os.getenv("ARCHIVE_URL", "").rstrip("/"),
            archive_key=os.getenv("ARCHIVE_KEY", ""),
            redis_url=os.getenv("REDIS_URL", ""),
            deadline_timezone=os.getenv(
                "DEADLINE_TIMEZONE", cls.deadline_timezone
            ),
            logger_folder=os.getenv("LOGGER_FOLDER", "out/logs"),
        )
