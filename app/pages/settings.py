from typing import Annotated
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.user import User
from app.pages import current_user_page, templates

router = APIRouter()


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(
    request: Request,
    saved: bool = Query(default=False),
    user: User = Depends(current_user_page),
):
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={
            "user": user,
            "active_page": "settings",
            "saved": saved,
        },
    )


@router.post("/settings")
async def save_settings_form(
    daily_budget_minutes: Annotated[int, Form(ge=15, le=720)] = 90,
    timezone: Annotated[str, Form(max_length=50)] = "Europe/Moscow",
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    user.daily_budget_minutes = daily_budget_minutes
    user.timezone = timezone.strip() or "Europe/Moscow"
    db.add(user)
    await db.commit()

    return RedirectResponse(url="/settings?saved=true", status_code=status.HTTP_303_SEE_OTHER)
