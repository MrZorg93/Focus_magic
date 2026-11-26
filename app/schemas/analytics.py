from datetime import date
from pydantic import BaseModel, Field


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


class DailyStats(BaseModel):
    total: int = Field(..., ge=0)
    completed: int = Field(..., ge=0)
    completion_rate: int = Field(..., ge=0, le=100)
    duration_hours: float = Field(..., ge=0.0)


class CalendarAnalyticsResponse(BaseModel):
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    summary: CalendarSummary
    daily: dict[date, DailyStats]
