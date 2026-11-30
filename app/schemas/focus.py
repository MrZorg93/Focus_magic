from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional
from zoneinfo import ZoneInfo

from app.models.focus import FocusLevel

DEFAULT_TZ = ZoneInfo("Europe/Moscow")


class FocusBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=500)
    # --- Новые поля CJM ---
    expected_result: Optional[str] = Field(None, max_length=500)
    planned_minutes: int = Field(default=60, ge=5, le=720)
    scheduled_hour: Optional[int] = Field(None, ge=0, le=23)
    # ----------------------
    target_date: date
    level: FocusLevel
    parent_id: Optional[int] = None


class FocusCreate(FocusBase):
    @field_validator("target_date")
    @classmethod
    def date_not_in_past(cls, v: date) -> date:
        today_msk = datetime.now(DEFAULT_TZ).date()
        if v < today_msk:
            raise ValueError("target_date не может быть в прошлом")
        return v

    @model_validator(mode="after")
    def validate_parent_level(self) -> "FocusCreate":
        if self.level == FocusLevel.MONTH and self.parent_id is not None:
            raise ValueError("Фокус уровня MONTH не может иметь parent_id")
        return self


class FocusUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=500)
    # --- Новые поля CJM ---
    expected_result: Optional[str] = Field(None, max_length=500)
    planned_minutes: Optional[int] = Field(None, ge=5, le=720)
    scheduled_hour: Optional[int] = Field(None, ge=0, le=23)
    # ----------------------
    target_date: Optional[date] = None
    is_completed: Optional[bool] = None
    result: Optional[str] = Field(None, max_length=500)

    @field_validator("target_date")
    @classmethod
    def date_not_in_past(cls, v: Optional[date]) -> Optional[date]:
        today_msk = datetime.now(DEFAULT_TZ).date()
        if v is not None and v < today_msk:
            raise ValueError("target_date не может быть в прошлом")
        return v


class FocusComplete(BaseModel):
    """Схема завершения фокуса (result опционален для быстрого закрытия чекбоксом)."""
    result: Optional[str] = Field(None, max_length=500)

    @field_validator("result")
    @classmethod
    def normalize_result(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None


class FocusRead(FocusBase):
    id: int
    is_completed: bool
    result: Optional[str]
    start_time: Optional[datetime]
    completed_at: Optional[datetime]
    duration_hours: Optional[float]

    model_config = {"from_attributes": True}
