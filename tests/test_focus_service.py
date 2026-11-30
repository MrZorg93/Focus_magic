from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.focus import FocusLevel
from app.models.user import User
from app.schemas.focus import FocusComplete, FocusCreate
from app.services.focus_service import FocusService

MSK = ZoneInfo("Europe/Moscow")


def future_date(days: int = 1):
    return (datetime.now(MSK) + timedelta(days=days)).date()


async def test_cascade_creation_month_week_day(
    db_session: AsyncSession, test_user: User
):
    target = future_date(2)

    month_focus = await FocusService.create(
        db_session,
        FocusCreate(title="Цель месяца", level=FocusLevel.MONTH, target_date=target),
        user_id=test_user.id,
    )
    assert month_focus.id is not None
    assert month_focus.start_time is None

    week_focus = await FocusService.create(
        db_session,
        FocusCreate(
            title="Цель недели",
            level=FocusLevel.WEEK,
            target_date=target,
            parent_id=month_focus.id,
        ),
        user_id=test_user.id,
    )
    assert week_focus.parent_id == month_focus.id

    day_focus = await FocusService.create(
        db_session,
        FocusCreate(
            title="Задача дня",
            level=FocusLevel.DAY,
            target_date=target,
            parent_id=week_focus.id,
        ),
        user_id=test_user.id,
    )
    assert day_focus.parent_id == week_focus.id
    assert day_focus.start_time is not None


async def test_cascade_rejects_wrong_parent_level(
    db_session: AsyncSession, test_user: User
):
    target = future_date(1)
    month_focus = await FocusService.create(
        db_session,
        FocusCreate(title="Месяц", level=FocusLevel.MONTH, target_date=target),
        user_id=test_user.id,
    )

    # По CJM-05 DAY можно привязать напрямую к MONTH
    day_under_month = await FocusService.create(
        db_session,
        FocusCreate(
            title="День напрямую к месяцу",
            level=FocusLevel.DAY,
            target_date=target,
            parent_id=month_focus.id,
            expected_result="Закрыть ключевую задачу",
            planned_minutes=45,
        ),
        user_id=test_user.id,
    )
    assert day_under_month.parent_id == month_focus.id
    assert day_under_month.expected_result == "Закрыть ключевую задачу"
    assert day_under_month.planned_minutes == 45

    # Попытка привязать WEEK к дочернему DAY должна отклоняться с 422
    with pytest.raises(HTTPException) as exc:
        await FocusService.create(
            db_session,
            FocusCreate(
                title="Неделя под днём",
                level=FocusLevel.WEEK,
                target_date=target,
                parent_id=day_under_month.id,
            ),
            user_id=test_user.id,
        )
    assert exc.value.status_code == 422


async def test_cascade_isolates_users(
    db_session: AsyncSession, test_user: User, other_user: User
):
    target = future_date(1)
    foreign_month = await FocusService.create(
        db_session,
        FocusCreate(title="Чужой месяц", level=FocusLevel.MONTH, target_date=target),
        user_id=other_user.id,
    )

    with pytest.raises(HTTPException) as exc:
        await FocusService.create(
            db_session,
            FocusCreate(
                title="Попытка привязки к чужому родителю",
                level=FocusLevel.WEEK,
                target_date=target,
                parent_id=foreign_month.id,
            ),
            user_id=test_user.id,
        )
    assert exc.value.status_code == 404


async def test_complete_reopen_and_double_complete_conflict(
    db_session: AsyncSession, test_user: User
):
    target = future_date(1)
    focus = await FocusService.create(
        db_session,
        FocusCreate(title="Месячный фокус", level=FocusLevel.MONTH, target_date=target),
        user_id=test_user.id,
    )

    completed = await FocusService.complete(
        db_session, focus.id, FocusComplete(result="Готово"), user_id=test_user.id
    )
    assert completed.is_completed is True
    assert completed.result == "Готово"
    assert completed.completed_at is not None

    # Повторное завершение должно вернуть 409 Conflict
    with pytest.raises(HTTPException) as exc:
        await FocusService.complete(
            db_session, focus.id, FocusComplete(result="Еще раз"), user_id=test_user.id
        )
    assert exc.value.status_code == 409

    reopened = await FocusService.reopen(db_session, focus.id, user_id=test_user.id)
    assert reopened.is_completed is False
    assert reopened.completed_at is None
    assert reopened.duration_hours is None
