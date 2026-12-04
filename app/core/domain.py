from datetime import UTC, datetime
from enum import StrEnum


class SortOrder(StrEnum):
    NEWEST = "newest"
    PRIORITY = "priority"
    DUE = "due"


def duration_seconds(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds()


def now_utc() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)
