from datetime import date, datetime, time
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.ext.associationproxy import association_proxy
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    first_name: Mapped[str] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    login: Mapped[str] = mapped_column(String(40), unique=True)
    password_hash: Mapped[str] = mapped_column(String(120))


class LoginSession(Base):
    __tablename__ = "login_sessions"

    refresh_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    access_hash: Mapped[str] = mapped_column(String(64), unique=True)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    access_expires_at: Mapped[datetime]
    refresh_expires_at: Mapped[datetime]


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("owner_id", "name_key", name="uq_category_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(60))
    name_key: Mapped[str] = mapped_column(String(180))


class TaskReminder(Base):
    __tablename__ = "task_reminders"

    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    minutes: Mapped[int] = mapped_column(primary_key=True)


class Task(Base):
    reminders: Mapped[list[TaskReminder]] = relationship(
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by=TaskReminder.minutes.desc(),
    )
    reminder_minutes = association_proxy(
        "reminders",
        "minutes",
        creator=lambda minutes: TaskReminder(minutes=minutes),
    )

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 3", name="ck_priority"),
        CheckConstraint(
            "(completed AND completed_at IS NOT NULL "
            "AND completed_at >= created_at) OR "
            "(NOT completed AND completed_at IS NULL)",
            name="ck_completion",
        ),
        Index("ix_tasks_owner_created", "owner_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(1000))
    priority: Mapped[int]
    due_date: Mapped[date | None]
    due_time: Mapped[time | None]
    created_at: Mapped[datetime]
    completed: Mapped[bool] = mapped_column(Boolean)
    completed_at: Mapped[datetime | None]
