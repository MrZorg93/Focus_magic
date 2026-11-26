import calendar
from datetime import date, datetime, time, timezone
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from zoneinfo import ZoneInfo

from app.models.focus import Focus, FocusLevel
from app.schemas.focus import FocusComplete, FocusCreate

DEFAULT_TZ = ZoneInfo("Europe/Moscow")

# noinspection PyClassHasNoInit
class FocusService:

    @staticmethod
    async def _get_parent_or_404(
            db: AsyncSession, parent_id: int | None, expected_level: FocusLevel, user_id: int
    ) -> Focus:
        if parent_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Для данного уровня требуется родительский фокус уровня {expected_level.value}",
            )

        result = await db.execute(
            select(Focus).where(Focus.id == parent_id, Focus.user_id == user_id)
        )
        parent = result.scalar_one_or_none()
        if not parent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Родительский фокус id={parent_id} не найден",
            )
        if parent.level != expected_level:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Родитель должен иметь level={expected_level.value}, получен {parent.level.value}",
            )
        return parent

    @classmethod
    async def get_by_id(
            cls, db: AsyncSession, focus_id: int, user_id: int
    ) -> Focus | None:
        stmt = (
            select(Focus)
            .options(
                selectinload(Focus.children),
                selectinload(Focus.parent),
            )
            .where(Focus.id == focus_id, Focus.user_id == user_id)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def get_focuses(
            cls,
            db: AsyncSession,
            user_id: int,
            year: int,
            month: int,
            level: FocusLevel | None = FocusLevel.MONTH,
            target_date: date | None = None,
    ) -> list[Focus]:
        stmt = select(Focus).where(Focus.user_id == user_id)

        if target_date is not None:
            # Фильтруем строго по выбранному дню из календаря
            stmt = stmt.where(Focus.target_date == target_date)
        else:
            # Иначе берем весь диапазон выбранного месяца
            _, last_day = calendar.monthrange(year, month)
            start_date = date(year, month, 1)
            end_date = date(year, month, last_day)
            stmt = stmt.where(
                Focus.target_date >= start_date,
                Focus.target_date <= end_date,
                )

        if level is not None:
            stmt = stmt.where(Focus.level == level)

        stmt = stmt.order_by(
            Focus.is_completed.asc(),
            Focus.target_date.asc(),
            Focus.id.desc(),
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def create(cls, db: AsyncSession, data: FocusCreate, user_id: int) -> Focus:
        # 1. Валидация каскада с обращением к БД
        if data.parent_id is not None:
            if data.level == FocusLevel.WEEK:
                await cls._get_parent_or_404(db, data.parent_id, FocusLevel.MONTH, user_id)
            elif data.level == FocusLevel.DAY:
                await cls._get_parent_or_404(db, data.parent_id, FocusLevel.WEEK, user_id)
        elif data.level == FocusLevel.MONTH and data.parent_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Фокус уровня MONTH не может иметь parent_id",
            )

        # 2. Расчёт start_time для DAY
        start_time = None
        if data.level == FocusLevel.DAY:
            start_time = datetime.now(timezone.utc)

        focus = Focus(
            user_id=user_id,
            parent_id=data.parent_id,
            level=data.level,
            title=data.title,
            description=data.description,
            target_date=data.target_date,
            start_time=start_time,
            is_completed=False,
        )
        db.add(focus)
        await db.commit()
        await db.refresh(focus)
        return focus

    @classmethod
    async def complete(
            cls, db: AsyncSession, focus_id: int, data: FocusComplete, user_id: int
    ) -> Focus:
        result = await db.execute(
            select(Focus).where(Focus.id == focus_id, Focus.user_id == user_id)
        )
        focus = result.scalar_one_or_none()
        if not focus:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фокус не найден")

        if focus.is_completed:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Фокус уже завершён")

        now = datetime.now(timezone.utc)
        focus.is_completed = True
        focus.result = data.result
        focus.completed_at = now

        if focus.level == FocusLevel.DAY and focus.start_time:
            start_dt = focus.start_time
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            delta = now - start_dt
            focus.duration_hours = round(max(0.0, delta.total_seconds()) / 3600, 2)

        await db.commit()
        await db.refresh(focus)
        return focus

    @classmethod
    async def reopen(cls, db: AsyncSession, focus_id: int, user_id: int) -> Focus:
        result = await db.execute(
            select(Focus).where(Focus.id == focus_id, Focus.user_id == user_id)
        )
        focus = result.scalar_one_or_none()
        if not focus:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фокус не найден")

        focus.is_completed = False
        focus.completed_at = None
        focus.duration_hours = None

        await db.commit()
        await db.refresh(focus)
        return focus

    @classmethod
    async def toggle(cls, db: AsyncSession, focus_id: int, user_id: int) -> Focus:
        result = await db.execute(
            select(Focus).where(Focus.id == focus_id, Focus.user_id == user_id)
        )
        focus = result.scalar_one_or_none()
        if not focus:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фокус не найден")

        if focus.is_completed:
            return await cls.reopen(db, focus_id, user_id)
        return await cls.complete(db, focus_id, FocusComplete(result=focus.result), user_id)
