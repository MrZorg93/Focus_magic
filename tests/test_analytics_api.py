from datetime import date
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.focus import Focus, FocusLevel
from app.models.user import User


async def test_analytics_calendar_empty_month(client: AsyncClient):
    resp = await client.get("/api/analytics/calendar", params={"year": 2026, "month": 2})
    assert resp.status_code == 200

    data = resp.json()
    assert data["year"] == 2026
    assert data["month"] == 2
    assert data["daily_budget_minutes"] == 90
    assert len(data["daily"]) == 28  # Февраль 2026 (не високосный)
    assert data["summary"] == {
        "month_completed": 0,
        "month_total": 0,
        "month_completion_rate": 0,
        "planned_minutes_total": 0,
        "actual_minutes_total": 0,
        "avg_focus_minutes": 0,
        "budget_adherence_rate": 100,       
        "week_completed": 0,
        "week_total": 0,
        "week_completion_rate": 0,
        "day_completed": 0,
        "day_total": 0,
        "day_completion_rate": 0,
    }


async def test_analytics_calendar_aggregates_stats(
    client: AsyncClient, db_session: AsyncSession, test_user: User
):
    m = Focus(
        user_id=test_user.id,
        level=FocusLevel.MONTH,
        title="Месяц",
        target_date=date(2026, 11, 1),
        is_completed=True,
    )
    db_session.add(m)
    await db_session.flush()

    w = Focus(
        user_id=test_user.id,
        parent_id=m.id,
        level=FocusLevel.WEEK,
        title="Неделя",
        target_date=date(2026, 11, 5),
        is_completed=False,
    )
    db_session.add(w)
    await db_session.flush()

    d1 = Focus(
        user_id=test_user.id,
        parent_id=w.id,
        level=FocusLevel.DAY,
        title="День 1",
        target_date=date(2026, 11, 10),
        is_completed=True,
        duration_hours=2.5,
        planned_minutes=90,
    )
    d2 = Focus(
        user_id=test_user.id,
        parent_id=w.id,
        level=FocusLevel.DAY,
        title="День 2",
        target_date=date(2026, 11, 10),
        is_completed=False,
        planned_minutes=45,
        duration_hours=None,
    )
    db_session.add_all([d1, d2])
    await db_session.commit()

    resp = await client.get("/api/analytics/calendar", params={"year": 2026, "month": 11})
    assert resp.status_code == 200
    body = resp.json()

    assert body["summary"]["month_completion_rate"] == 100
    assert body["summary"]["week_completion_rate"] == 0
    assert body["summary"]["day_completed"] == 1
    assert body["summary"]["day_total"] == 2
    assert body["summary"]["day_completion_rate"] == 50
    assert body["summary"]["planned_minutes_total"] == 135
    assert body["summary"]["actual_minutes_total"] == 150

    day_10 = body["daily"]["2026-11-10"]
    assert day_10["total"] == 2
    assert day_10["completed"] == 1
    assert day_10["completion_rate"] == 50
    assert day_10["duration_hours"] == 2.5
    assert day_10["planned_minutes"] == 135
    assert day_10["actual_minutes"] == 150
    assert len(day_10["items"]) == 2


async def test_analytics_calendar_validates_query_params(client: AsyncClient):
    resp = await client.get("/api/analytics/calendar", params={"year": 1999, "month": 13})
    assert resp.status_code == 422

async def test_analytics_calendar_requires_auth(anon_client: AsyncClient):
    resp = await anon_client.get(
        "/api/analytics/calendar", params={"year": 2026, "month": 11}
    )
    assert resp.status_code == 401


async def test_analytics_calendar_isolates_users(
    client: AsyncClient, db_session: AsyncSession, other_user: User
):
    foreign_focus = Focus(
        user_id=other_user.id,
        level=FocusLevel.MONTH,
        title="Чужой фокус для аналитики",
        target_date=date(2026, 11, 15),
        is_completed=True,
    )
    db_session.add(foreign_focus)
    await db_session.commit()

    resp = await client.get(
        "/api/analytics/calendar", params={"year": 2026, "month": 11}
    )
    assert resp.status_code == 200
    assert resp.json()["summary"]["month_total"] == 0
