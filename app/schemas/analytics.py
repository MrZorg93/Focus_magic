from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class DailyFocusItem(BaseModel):
    id: int
    title: str
    is_completed: bool
    planned_minutes: int = Field(default=60, ge=0)
    scheduled_hour: Optional[int] = Field(default=None, ge=0, le=23)


class CalendarSummary(BaseModel):
    month_completed: int = Field(..., ge=0)
    month_total: int = Field(..., ge=0)
    month_completion_rate: int = Field(..., ge=0, le=100)
    week_completed: int = Field(..., ge=0)
    week_total: int = Field(..., ge=0)
    week_completion_rate: int = Field(..., ge=0, le=100)
    day_completed: int = Field(..., ge=0)
    day_total: int = Field(..., ge=0)
    day_completion_rate: int = Field(..., ge=0, le=100)
    # Новые сводные метрики для Экранов 14 и 16
    planned_minutes_total: int = Field(default=0, ge=0)
    actual_minutes_total: int = Field(default=0, ge=0)
    avg_focus_minutes: int = Field(default=0, ge=0)
    budget_adherence_rate: int = Field(default=100, ge=0, le=100)


class DailyStats(BaseModel):
    total: int = Field(..., ge=0)
    completed: int = Field(..., ge=0)
    completion_rate: int = Field(..., ge=0, le=100)
    duration_hours: float = Field(..., ge=0.0)
    # Новые суточные метрики для Экранов 03 и 07
    planned_minutes: int = Field(default=0, ge=0)
    actual_minutes: int = Field(default=0, ge=0)
    items: list[DailyFocusItem] = Field(default_factory=list)


class CalendarAnalyticsResponse(BaseModel):
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    daily_budget_minutes: int = Field(default=90, ge=15)
    summary: CalendarSummary
    daily: dict[date, DailyStats]
