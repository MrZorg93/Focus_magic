from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from zoneinfo import ZoneInfo

from app.api.v1.auth import fastapi_users
from app.core.database import get_async_session
from app.models.focus import FocusLevel
from app.models.user import User
from app.schemas.focus import FocusComplete, FocusCreate
from app.services.analytics_service import AnalyticsService
from app.services.focus_service import FocusService

DEFAULT_TZ = ZoneInfo("Europe/Moscow")

router = APIRouter()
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


@router.get("/", response_class=HTMLResponse)
async def index(user: User | None = Depends(optional_current_user)):
    target_url = "/calendar" if user else "/login"
    return RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)


@router.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    user: User | None = Depends(optional_current_user),
):
    if user:
        return RedirectResponse(url="/calendar", status_code=status.HTTP_302_FOUND)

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
    response = RedirectResponse(
        url="/login",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    response.delete_cookie(
        key="focus_auth",
        path="/",
        httponly=True,
        samesite="lax",
    )
    return response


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


@router.get("/focuses", response_class=HTMLResponse)
async def focuses_page(
    request: Request,
    level: FocusLevel = Query(default=FocusLevel.MONTH),
    target_date: date | None = Query(default=None),
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    today = datetime.now(DEFAULT_TZ).date()
    ref_date = target_date or today

    focuses = await FocusService.get_focuses(
        db=db,
        user_id=user.id,
        year=ref_date.year,
        month=ref_date.month,
        level=level,
        target_date=target_date,
    )

    period_label = (
        target_date.strftime("%d.%m.%Y")
        if target_date
        else f"{MONTHS_RU[ref_date.month]} {ref_date.year}"
    )

    return templates.TemplateResponse(
        request=request,
        name="focus_list.html",
        context={
            "user": user,
            "active_page": "focuses",
            "today": today,
            "selected_date": target_date,
            "focuses": focuses,
            "active_level": level.value,
            "current_month": period_label,
        },
    )


@router.post("/focuses/create")
async def create_focus_form(
    title: Annotated[str, Form(min_length=1, max_length=150)],
    level: Annotated[FocusLevel, Form()],
    target_date: Annotated[date, Form()],
    description: Annotated[str | None, Form(max_length=500)] = None,
    parent_id: Annotated[int | None, Form()] = None,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    clean_description = (
        description.strip() if description and description.strip() else None
    )

    try:
        data = FocusCreate(
            title=title.strip(),
            description=clean_description,
            level=level,
            target_date=target_date,
            parent_id=parent_id,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=exc.errors(),
        )

    await FocusService.create(db=db, data=data, user_id=user.id)

    redirect_url = f"/focuses/{parent_id}" if parent_id else f"/focuses?level={level.value}"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/focuses/{focus_id}", response_class=HTMLResponse)
async def focus_detail_page(
    request: Request,
    focus_id: int,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    focus = await FocusService.get_by_id(db=db, focus_id=focus_id, user_id=user.id)
    if not focus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фокус не найден")

    return templates.TemplateResponse(
        request=request,
        name="focus_detail.html",
        context={
            "user": user,
            "active_page": "focuses",
            "focus": focus,
        },
    )


@router.post("/focuses/{focus_id}/complete")
async def complete_focus_form(
    focus_id: int,
    result: Annotated[str | None, Form(max_length=500)] = None,
    next_url: Annotated[str | None, Form()] = None,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    clean_result = result.strip() if result and result.strip() else None
    await FocusService.complete(
        db=db,
        focus_id=focus_id,
        data=FocusComplete(result=clean_result),
        user_id=user.id,
    )
    redirect_url = (
        next_url
        if (next_url and next_url.startswith("/") and not next_url.startswith("//"))
        else f"/focuses/{focus_id}"
    )
    return RedirectResponse(
        url=redirect_url,
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/focuses/{focus_id}/reopen")
async def reopen_focus_form(
    focus_id: int,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    await FocusService.reopen(db=db, focus_id=focus_id, user_id=user.id)
    return RedirectResponse(
        url=f"/focuses/{focus_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/focuses/{focus_id}/toggle")
async def toggle_focus_form(
    focus_id: int,
    next_url: Annotated[str | None, Form()] = None,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    focus = await FocusService.toggle(db=db, focus_id=focus_id, user_id=user.id)
    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        redirect_url = next_url
    elif focus.parent_id:
        redirect_url = f"/focuses/{focus.parent_id}"
    else:
        redirect_url = f"/focuses/{focus.id}"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)
