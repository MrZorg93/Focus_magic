from datetime import date, datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.focus import FocusLevel
from app.models.user import User
from app.pages import DEFAULT_TZ, MONTHS_RU, current_user_page, templates
from app.schemas.focus import FocusComplete, FocusCreate, FocusUpdate
from app.services.focus_service import FocusService

router = APIRouter()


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
    parent_candidates = await FocusService.get_parent_candidates(db=db, user_id=user.id)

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
            "parent_candidates": parent_candidates,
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
    expected_result: Annotated[str | None, Form(max_length=500)] = None,
    planned_minutes: Annotated[int, Form()] = 60,
    scheduled_hour: Annotated[str | None, Form()] = None,
    parent_id: Annotated[str | None, Form()] = None,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    clean_desc = description.strip() if description and description.strip() else None
    clean_exp = expected_result.strip() if expected_result and expected_result.strip() else None
    parsed_parent = int(parent_id) if parent_id and parent_id.strip() else None
    parsed_hour = int(scheduled_hour) if scheduled_hour and scheduled_hour.strip() else None

    try:
        data = FocusCreate(
            title=title.strip(),
            description=clean_desc,
            expected_result=clean_exp,
            planned_minutes=planned_minutes,
            scheduled_hour=parsed_hour,
            level=level,
            target_date=target_date,
            parent_id=parsed_parent,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=exc.errors(),
        )

    await FocusService.create(db=db, data=data, user_id=user.id)

    redirect_url = f"/focuses/{parsed_parent}" if parsed_parent else f"/focuses?level={level.value}"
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
            "subtasks": focus.children,
        },
    )


@router.post("/focuses/{focus_id}/edit")
async def edit_focus_form(
    focus_id: int,
    title: Annotated[str, Form(min_length=1, max_length=150)],
    description: Annotated[str | None, Form(max_length=500)] = None,
    expected_result: Annotated[str | None, Form(max_length=500)] = None,
    planned_minutes: Annotated[int, Form()] = 60,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    data = FocusUpdate(
        title=title.strip(),
        description=description.strip() if description and description.strip() else None,
        expected_result=expected_result.strip() if expected_result and expected_result.strip() else None,
        planned_minutes=planned_minutes,
    )
    await FocusService.update(db=db, focus_id=focus_id, data=data, user_id=user.id)
    return RedirectResponse(url=f"/focuses/{focus_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/focuses/{focus_id}/start")
async def start_focus_timer_form(
    focus_id: int,
    next_url: Annotated[str | None, Form()] = None,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    await FocusService.start_timer(db=db, focus_id=focus_id, user_id=user.id)
    redirect_url = (
        next_url
        if (next_url and next_url.startswith("/") and not next_url.startswith("//"))
        else "/"
    )
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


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
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/focuses/{focus_id}/reopen")
async def reopen_focus_form(
    focus_id: int,
    user: User = Depends(current_user_page),
    db: AsyncSession = Depends(get_async_session),
):
    await FocusService.reopen(db=db, focus_id=focus_id, user_id=user.id)
    return RedirectResponse(url=f"/focuses/{focus_id}", status_code=status.HTTP_303_SEE_OTHER)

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

