from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from zoneinfo import ZoneInfo

from app.api.v1.auth import fastapi_users
from app.core.database import get_async_session
from app.models.focus import FocusLevel
from app.models.user import User
from app.services.analytics_service import AnalyticsService
from app.services.focus_service import FocusService

DEFAULT_TZ = ZoneInfo("Europe/Moscow")

templates = Jinja2Templates(directory="app/templates")


def format_msk(dt: datetime | None, fmt: str = "%d.%m.%Y %H:%M") -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(DEFAULT_TZ).strftime(fmt)


templates.env.filters["msk"] = format_msk

MONTHS_RU = {
    1: "Январь", 2: "Февраль", 3: "Март", 4: "Апрель",
    5: "Май", 6: "Июнь", 7: "Июль", 8: "Август",
    9: "Сентябрь", 10: "Октябрь", 11: "Ноябрь", 12: "Декабрь",
}


class RequiresLoginException(Exception):
    """Исключение для перехвата неавторизованного доступа к HTML-страницам."""
    pass


optional_current_user = fastapi_users.current_user(optional=True, active=True)


async def current_user_page(
    user: User | None = Depends(optional_current_user),
) -> User:
    if not user:
        raise RequiresLoginException()
    return user


router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    user: User | None = Depends(optional_current_user),
    db: AsyncSession = Depends(get_async_session),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    today = datetime.now(DEFAULT_TZ).date()
    analytics = await AnalyticsService.get_calendar(
        db=db, user_id=user.id, year=today.year, month=today.month
    )
    day_focuses = await FocusService.get_focuses(
        db=db, user_id=user.id, year=today.year, month=today.month,
        level=FocusLevel.DAY, target_date=today,
    )
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={
            "user": user,
            "active_page": "home",
            "today": today,
            "analytics": analytics,
            "day_focuses": day_focuses,
        },
    )


@router.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    user: User | None = Depends(optional_current_user),
):
    if user:
        return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)

    return templates.TemplateResponse(
        request=request,
        name="auth.html",
        context={
            "google_url": "/auth/google/authorize",
            "yandex_url": "/auth/yandex/authorize",
        },
    )


@router.post("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key="focus_auth", path="/", httponly=True, samesite="lax")
    return response


# Подключаем модули остальных разделов сайдбара
from app.pages import analytics, calendar, focuses, settings  # noqa: E402

router.include_router(calendar.router)
router.include_router(focuses.router)
router.include_router(analytics.router)
router.include_router(settings.router)
