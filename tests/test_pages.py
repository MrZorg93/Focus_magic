from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.focus import Focus
from app.models.user import User

MSK = ZoneInfo("Europe/Moscow")


def tomorrow_iso() -> str:
    return (datetime.now(MSK) + timedelta(days=1)).date().isoformat()


async def test_unauthenticated_redirects_to_login(anon_client: AsyncClient):
    resp = await anon_client.get("/calendar", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?next=/calendar"

    login_resp = await anon_client.get("/login")
    assert login_resp.status_code == 200
    assert "/auth/yandex/authorize" in login_resp.text
    assert "/auth/google/authorize" in login_resp.text


async def test_calendar_and_focus_list_pages_render(client: AsyncClient):
    home_resp = await client.get("/")
    assert home_resp.status_code == 200
    assert "Сегодняшний фокус" in home_resp.text

    cal_resp = await client.get("/calendar")
    assert cal_resp.status_code == 200
    assert "Календарь" in cal_resp.text

    list_resp = await client.get("/focuses")
    assert list_resp.status_code == 200
    assert "Фокусы на месяц" in list_resp.text

    analytics_resp = await client.get("/analytics")
    assert analytics_resp.status_code == 200
    assert "Аналитика продуктивности" in analytics_resp.text

    settings_resp = await client.get("/settings")
    assert settings_resp.status_code == 200
    assert "Настройки" in settings_resp.text


async def test_html_cascade_flow_create_toggle_complete_reopen(
    client: AsyncClient, db_session: AsyncSession, test_user: User
):
    target = tomorrow_iso()

    # 1. Создание фокуса месяца через HTML-форму
    create_month = await client.post(
        "/focuses/create",
        data={
            "title": "Запустить релиз",
            "level": "month",
            "target_date": target,
            "expected_result": "Релиз в продакшене",
            "planned_minutes": "120",
            "description": "Описание месяца",
        },
        follow_redirects=False,
    )
    assert create_month.status_code == 303
    assert create_month.headers["location"] == "/focuses?level=month"

    result = await db_session.execute(
        select(Focus).where(Focus.user_id == test_user.id, Focus.title == "Запустить релиз")
    )
    month_focus = result.scalar_one()
    assert month_focus.expected_result == "Релиз в продакшене"
    assert month_focus.planned_minutes == 120

    # 2. Создание дочернего шага недели со страницы деталей
    create_week = await client.post(
        "/focuses/create",
        data={
            "title": "Подготовить тесты",
            "level": "week",
            "target_date": target,
            "parent_id": str(month_focus.id),
        },
        follow_redirects=False,
    )
    assert create_week.status_code == 303
    assert create_week.headers["location"] == f"/focuses/{month_focus.id}"

    week_res = await db_session.execute(
        select(Focus).where(Focus.parent_id == month_focus.id)
    )
    week_focus = week_res.scalar_one()

    # 3. Переключение чекбокса дочернего фокуса (toggle)
    toggle_resp = await client.post(
        f"/focuses/{week_focus.id}/toggle", follow_redirects=False
    )
    assert toggle_resp.status_code == 303
    assert toggle_resp.headers["location"] == f"/focuses/{month_focus.id}"

    # 4. Завершение и переоткрытие родительского фокуса
    complete_resp = await client.post(
        f"/focuses/{month_focus.id}/complete",
        data={"result": "Успешно завершено"},
        follow_redirects=False,
    )
    assert complete_resp.status_code == 303

    detail_resp = await client.get(f"/focuses/{month_focus.id}")
    assert detail_resp.status_code == 200
    assert "Успешно завершено" in detail_resp.text

    reopen_resp = await client.post(
        f"/focuses/{month_focus.id}/reopen", follow_redirects=False
    )
    assert reopen_resp.status_code == 303


async def test_settings_form_updates_user_preferences(
    client: AsyncClient, db_session: AsyncSession, test_user: User
):
    resp = await client.post(
        "/settings",
        data={"daily_budget_minutes": "150", "timezone": "Asia/Yekaterinburg"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/settings?saved=true"

    await db_session.refresh(test_user)
    assert test_user.daily_budget_minutes == 150
    assert test_user.timezone == "Asia/Yekaterinburg"