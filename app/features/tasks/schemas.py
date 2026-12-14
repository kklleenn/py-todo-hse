from datetime import UTC, date, datetime, time
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    model_validator,
)

from app.core.domain import SortOrder

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
]
Priority = Annotated[int, Field(ge=1, le=3, strict=True)]


def parse_due_time(value):
    if not isinstance(value, (str, time)):
        raise ValueError("Введите время в формате ЧЧ:ММ")
    return value


def ensure_local_minute(value: time) -> time:
    if value.tzinfo is not None or value.second or value.microsecond:
        raise ValueError("Укажите местное время с точностью до минуты")
    return value


DueTime = Annotated[
    time, BeforeValidator(parse_due_time), AfterValidator(ensure_local_minute)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CategoryInput(Input):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    ]


class CategoryView(CategoryInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


def unique_minutes(values: list[int]) -> list[int]:
    if len(set(values)) != len(values):
        raise ValueError("Время напоминаний не должно повторяться")
    return sorted(values, reverse=True)


Minutes = Annotated[int, Field(strict=True, ge=1, le=1440)]
Reminders = Annotated[
    list[Minutes], Field(max_length=8), AfterValidator(unique_minutes)
]


class TaskInput(Input):
    reminder_minutes: Reminders = Field(default_factory=list)
    title: Title
    description: Description | None = None
    category_id: UUID | None = None
    priority: Priority = 2
    due_date: date | None = None
    due_time: DueTime | None = None

    @model_validator(mode="after")
    def require_date_for_time(self):
        if self.reminder_minutes and self.due_time is None:
            raise ValueError("Для напоминаний укажите дату и время")
        if self.due_time is not None and self.due_date is None:
            raise ValueError("Укажите дату срока вместе со временем")
        return self


class TaskPatch(Input):
    reminder_minutes: Reminders = Field(default_factory=list)
    title: Title | None = None
    description: Description | None = None
    category_id: UUID | None = None
    priority: Priority | None = None
    due_date: date | None = None
    due_time: DueTime | None = None

    @model_validator(mode="after")
    def require_non_nullable_fields(self):
        for field in ("title", "priority"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} нельзя очистить")
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно изменение")
        return self


class TaskStatus(Input):
    completed: Annotated[bool, Field(strict=True)]


class TaskView(TaskInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    completed: bool
    completed_at: datetime | None

    @field_serializer("created_at", "completed_at", when_used="json")
    def timestamp_to_utc(self, value: datetime | None):
        return value.replace(tzinfo=UTC) if value is not None else None


class TaskQuery(Input):
    search: str = Field(default="", max_length=1000)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)
    category_id: UUID | None = None
    completed: bool | None = None
    sort: SortOrder = SortOrder.NEWEST


class ReminderView(BaseModel):
    id: UUID
    title: str
    deadline: datetime
    minutes: int


class TaskPage(BaseModel):
    items: list[TaskView]
    total: int
    limit: int
    offset: int
