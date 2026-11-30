# JSON API для графиков и экспорта CSV
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user, get_async_session
from app.models.user import User
from app.schemas.analytics import CalendarAnalyticsResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter()


@router.get("/calendar", response_model=CalendarAnalyticsResponse)
async def calendar(
        year: int = Query(..., ge=2000, le=2100),
        month: int = Query(..., ge=1, le=12),
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await AnalyticsService.get_calendar(
        db=db,
        user_id=user.id,
        year=year,
        month=month,
        daily_budget_minutes=user.daily_budget_minutes,
    )