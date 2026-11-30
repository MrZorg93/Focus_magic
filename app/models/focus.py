import enum
from datetime import date, datetime, time, timezone
from sqlalchemy import (
    Boolean, Date, DateTime, Enum, Float, Integer, ForeignKey, String, Time
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import Optional

from app.models.base import Base


class FocusLevel(str, enum.Enum):
    MONTH = "month"
    WEEK = "week"
    DAY = "day"


class Focus(Base):
    __tablename__ = "focuses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("focuses.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    level: Mapped[FocusLevel] = mapped_column(Enum(FocusLevel), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500))

     # --- НОВЫЕ ПОЛЯ ПОД ОБНОВЛЁННЫЙ CJM ---
    expected_result: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # <-- НОВОЕ
    planned_minutes: Mapped[int] = mapped_column(Integer, default=60, server_default="60", nullable=False)  # <-- НОВОЕ
    scheduled_hour: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # <-- НОВОЕ (час 0..23 для таймлайна)
    # ---------------------------------------

    target_date: Mapped[date] = mapped_column(Date, nullable=False)

    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    result: Mapped[Optional[str]] = mapped_column(String(500))

    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Расчётное поле: храним, чтобы не пересчитывать в аналитике.
    # Вычисляется в сервисе при завершении: (completed_at - start_time).total_seconds() / 3600
    duration_hours: Mapped[Optional[float]] = mapped_column(Float)

    parent: Mapped[Optional["Focus"]] = relationship(
        remote_side="Focus.id", back_populates="children"
    )
    children: Mapped[list["Focus"]] = relationship(
        back_populates="parent", cascade="all, delete-orphan"
    )

    # Опционально: связь с User
    # user: Mapped["User"] = relationship(back_populates="focuses")