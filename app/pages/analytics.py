from datetime import datetime
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.user import User
from app.pages import DEFAULT_TZ, MONTHS_RU, current_user_page, templates
from app.services.analytics_service import AnalyticsService

router = APIRouter()


@router.get("/analytics", response_class=HTMLResponse)
async def analytics_page(
    request: Request,
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    now = datetime.now(DEFAULT_TZ)
    target_year = year or now.year
    target_month = month or now.month

    analytics = await AnalyticsService.get_calendar(
        db=db,
        user_id=user.id,
        year=target_year,
        month=target_month,
        daily_budget_minutes=user.daily_budget_minutes,
    )

    return templates.TemplateResponse(
        request=request,
        name="analytics.html",
        context={
            "user": user,
            "active_page": "analytics",
            "analytics": analytics,
            "current_month": f"{MONTHS_RU[target_month]} {target_year}",
            "selected_year": target_year,
            "selected_month": target_month,
        },
    )
