# JSON API фокусов + эндпоинты таймера (/start, /pause)
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user, get_async_session
from app.models.focus import FocusLevel
from app.models.user import User
from app.schemas.focus import FocusComplete, FocusCreate, FocusRead, FocusUpdate
from app.services.focus_service import FocusService

# Убираем prefix, так как он уже задан в main.py: app.include_router(focuses.router, prefix="/api/focuses")
router = APIRouter()


@router.get("", response_model=list[FocusRead])
async def list_focuses(
        year: int = Query(..., ge=2000, le=2100),
        month: int = Query(..., ge=1, le=12),
        level: FocusLevel | None = Query(default=None),
        target_date: date | None = Query(default=None),
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.get_focuses(
        db=db,
        user_id=user.id,
        year=year,
        month=month,
        level=level,
        target_date=target_date,
    )


@router.get("/{focus_id}", response_model=FocusRead)
async def get_focus(
        focus_id: int,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    focus = await FocusService.get_by_id(db=db, focus_id=focus_id, user_id=user.id)
    if not focus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фокус не найден")
    return focus


@router.post("", response_model=FocusRead, status_code=status.HTTP_201_CREATED)
async def create_focus(
        data: FocusCreate,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.create(db, data, user.id)

@router.patch("/{focus_id}", response_model=FocusRead)
async def update_focus(
        focus_id: int,
        data: FocusUpdate,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.update(db, focus_id, data, user.id)


@router.post("/{focus_id}/start", response_model=FocusRead)
async def start_focus_timer(
        focus_id: int,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.start_timer(db, focus_id, user.id)


@router.post("/{focus_id}/complete", response_model=FocusRead)
async def complete_focus(
        focus_id: int,
        data: FocusComplete,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.complete(db, focus_id, data, user.id)


@router.post("/{focus_id}/reopen", response_model=FocusRead)
async def reopen_focus(
        focus_id: int,
        db: AsyncSession = Depends(get_async_session),
        user: User = Depends(current_user),
):
    return await FocusService.reopen(db, focus_id, user.id)
