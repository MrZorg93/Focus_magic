from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.focus import Focus, FocusLevel
from app.models.user import User

MSK = ZoneInfo("Europe/Moscow")


def future_date(days: int = 1):
    return (datetime.now(MSK) + timedelta(days=days)).date()


async def test_focuses_api_requires_auth(anon_client: AsyncClient):
    today = future_date(0)
    resp = await anon_client.get(
        "/api/focuses", params={"year": today.year, "month": today.month}
    )
    assert resp.status_code == 401


async def test_focuses_api_create_cascade_and_get(client: AsyncClient):
    target = future_date(2)

    # 1. Создание фокуса уровня MONTH
    month_resp = await client.post(
        "/api/focuses",
        json={
            "title": "API Цель месяца",
            "description": "Описание месяца",
            "target_date": target.isoformat(),
            "level": "month",
        },
    )
    assert month_resp.status_code == 201
    month_data = month_resp.json()
    assert month_data["title"] == "API Цель месяца"
    assert month_data["level"] == "month"
    assert month_data["parent_id"] is None
    assert month_data["is_completed"] is False
    assert month_data["start_time"] is None

    # 2. Создание дочернего фокуса WEEK
    week_resp = await client.post(
        "/api/focuses",
        json={
            "title": "API Цель недели",
            "target_date": target.isoformat(),
            "level": "week",
            "parent_id": month_data["id"],
        },
    )
    assert week_resp.status_code == 201
    week_data = week_resp.json()
    assert week_data["parent_id"] == month_data["id"]

    # 3. Создание дочернего фокуса DAY
    day_resp = await client.post(
        "/api/focuses",
        json={
            "title": "API Задача дня",
            "target_date": target.isoformat(),
            "level": "day",
            "parent_id": week_data["id"],
        },
    )
    assert day_resp.status_code == 201
    day_data = day_resp.json()
    assert day_data["parent_id"] == week_data["id"]
    assert day_data["start_time"] is not None

    # 4. Получение конкретного фокуса по ID
    get_resp = await client.get(f"/api/focuses/{day_data['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == "API Задача дня"


async def test_focuses_api_standalone_week_and_day_without_parent(client: AsyncClient):
    target = future_date(1)

    week_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Самостоятельный фокус недели",
            "target_date": target.isoformat(),
            "level": "week",
        },
    )
    assert week_resp.status_code == 201
    week_data = week_resp.json()
    assert week_data["level"] == "week"
    assert week_data["parent_id"] is None

    day_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Самостоятельный фокус дня",
            "target_date": target.isoformat(),
            "level": "day",
        },
    )
    assert day_resp.status_code == 201
    day_data = day_resp.json()
    assert day_data["level"] == "day"
    assert day_data["parent_id"] is None
    assert day_data["start_time"] is not None


async def test_focuses_api_list_and_filters(
    client: AsyncClient, db_session: AsyncSession, test_user: User
):
    d1 = future_date(1)
    d2 = future_date(2)

    m = Focus(
        user_id=test_user.id,
        level=FocusLevel.MONTH,
        title="Месяц фильтра",
        target_date=d1,
    )
    db_session.add(m)
    await db_session.flush()

    w = Focus(
        user_id=test_user.id,
        parent_id=m.id,
        level=FocusLevel.WEEK,
        title="Неделя фильтра",
        target_date=d1,
    )
    db_session.add(w)
    await db_session.flush()

    day1 = Focus(
        user_id=test_user.id,
        parent_id=w.id,
        level=FocusLevel.DAY,
        title="День 1",
        target_date=d1,
    )
    day2 = Focus(
        user_id=test_user.id,
        parent_id=w.id,
        level=FocusLevel.DAY,
        title="День 2",
        target_date=d2,
    )
    db_session.add_all([day1, day2])
    await db_session.commit()

    # Фильтр по level=day и target_date=d2
    resp = await client.get(
        "/api/focuses",
        params={
            "year": d2.year,
            "month": d2.month,
            "level": "day",
            "target_date": d2.isoformat(),
        },
    )
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["title"] == "День 2"


async def test_focuses_api_validation_errors(client: AsyncClient):
    past = (datetime.now(MSK) - timedelta(days=1)).date()
    future = future_date(1)

    # 1. Дата в прошлом -> 422
    past_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Прошлое",
            "target_date": past.isoformat(),
            "level": "month",
        },
    )
    assert past_resp.status_code == 422

    # 2. MONTH с parent_id -> 422
    month_with_parent_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Месяц с родителем",
            "target_date": future.isoformat(),
            "level": "month",
            "parent_id": 1,
        },
    )
    assert month_with_parent_resp.status_code == 422

    # 3. По CJM-05 DAY можно привязать напрямую к MONTH -> 201
    month_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Родительский месяц",
            "target_date": future.isoformat(),
            "level": "month",
        },
    )
    month_id = month_resp.json()["id"]

    day_to_month_resp = await client.post(
        "/api/focuses",
        json={
            "title": "День напрямую в месяц",
            "target_date": future.isoformat(),
            "level": "day",
            "parent_id": month_id,
            "expected_result": "Готовый прототип",
            "planned_minutes": 90,
            "scheduled_hour": 10,
        },
    )
    assert day_to_month_resp.status_code == 201
    day_body = day_to_month_resp.json()
    assert day_body["expected_result"] == "Готовый прототип"
    assert day_body["planned_minutes"] == 90
    assert day_body["scheduled_hour"] == 10

    # 4. Нарушение иерархии: WEEK привязан к DAY -> 422
    wrong_hierarchy = await client.post(
        "/api/focuses",
        json={
            "title": "Неделя под днём",
            "target_date": future.isoformat(),
            "level": "week",
            "parent_id": day_body["id"],
        },
    )
    assert wrong_hierarchy.status_code == 422


async def test_focuses_api_update_and_timer_endpoints(client: AsyncClient):
    target = future_date(0)
    create_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Фокус для редактирования",
            "target_date": target.isoformat(),
            "level": "day",
            "planned_minutes": 60,
        },
    )
    focus_id = create_resp.json()["id"]

    # Обновление через PATCH
    patch_resp = await client.patch(
        f"/api/focuses/{focus_id}",
        json={"expected_result": "Новый результат", "planned_minutes": 120},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["expected_result"] == "Новый результат"
    assert patch_resp.json()["planned_minutes"] == 120

    # Перезапуск таймера
    start_resp = await client.post(f"/api/focuses/{focus_id}/start")
    assert start_resp.status_code == 200
    assert start_resp.json()["start_time"] is not None


async def test_focuses_api_complete_and_conflict(client: AsyncClient):
    target = future_date(1)
    create_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Фокус для завершения",
            "target_date": target.isoformat(),
            "level": "month",
        },
    )
    focus_id = create_resp.json()["id"]

    # Первое завершение с нормализацией пробелов в result
    complete_resp = await client.post(
        f"/api/focuses/{focus_id}/complete",
        json={"result": "   Отличный результат   "},
    )
    assert complete_resp.status_code == 200
    body = complete_resp.json()
    assert body["is_completed"] is True
    assert body["result"] == "Отличный результат"
    assert body["completed_at"] is not None

    # Повторное завершение -> 409 Conflict
    second_resp = await client.post(
        f"/api/focuses/{focus_id}/complete",
        json={"result": "Дубль"},
    )
    assert second_resp.status_code == 409


async def test_focuses_api_isolates_foreign_user(
    client: AsyncClient, db_session: AsyncSession, other_user: User
):
    foreign_focus = Focus(
        user_id=other_user.id,
        level=FocusLevel.MONTH,
        title="Чужой секретный фокус",
        target_date=future_date(1),
    )
    db_session.add(foreign_focus)
    await db_session.commit()
    await db_session.refresh(foreign_focus)

    get_resp = await client.get(f"/api/focuses/{foreign_focus.id}")
    assert get_resp.status_code == 404

    complete_resp = await client.post(
        f"/api/focuses/{foreign_focus.id}/complete",
        json={"result": "Попытка закрыть чужое"},
    )
    assert complete_resp.status_code == 404

async def test_focuses_api_complete_day_focus_calculates_duration(client: AsyncClient):
    target = future_date(0)  # сегодняшний день
    create_resp = await client.post(
        "/api/focuses",
        json={
            "title": "Дневная задача для замера времени",
            "target_date": target.isoformat(),
            "level": "day",
        },
    )
    assert create_resp.status_code == 201
    day_id = create_resp.json()["id"]

    complete_resp = await client.post(
        f"/api/focuses/{day_id}/complete",
        json={"result": "Выполнено за день"},
    )
    assert complete_resp.status_code == 200
    body = complete_resp.json()
    assert body["is_completed"] is True
    assert body["duration_hours"] is not None
    assert body["duration_hours"] >= 0.0
