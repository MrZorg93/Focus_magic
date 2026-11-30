from datetime import date, datetime
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.user import User
from app.pages import DEFAULT_TZ, MONTHS_RU, current_user_page, templates
from app.services.analytics_service import AnalyticsService

router = APIRouter()


@router.get("/calendar", response_class=HTMLResponse)
async def calendar_page(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    now = datetime.now(DEFAULT_TZ)
    target_year = year or now.year
    target_month = month or now.month
    first_weekday = date(target_year, target_month, 1).weekday()

    analytics = await AnalyticsService.get_calendar(
        db=db,
        user_id=user.id,
        year=target_year,
        month=target_month,
        daily_budget_minutes=user.daily_budget_minutes,
    )
    prev_year, prev_month = (target_year - 1, 12) if target_month == 1 else (target_year, target_month - 1)
    next_year, next_month = (target_year + 1, 1) if target_month == 12 else (target_year, target_month + 1)

    return templates.TemplateResponse(
        request=request,
        name="calendar.html",
        context={
            "user": user,
            "active_page": "calendar",
            "analytics": analytics,
            "current_month": f"{MONTHS_RU[target_month]} {target_year}",
            "selected_year": target_year,
            "selected_month": target_month,
            "first_weekday": first_weekday,
            "today": now.date(),
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
        },
    )
