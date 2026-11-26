from collections.abc import AsyncGenerator
import pytest
from fastapi_users.password import PasswordHelper
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_async_session
from app.main import app
from app.models.user import User


@pytest.fixture
async def raw_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Клиент без подмены current_user — проверяет реальную cookie-авторизацию."""
    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_async_session] = override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
async def login_user(db_session: AsyncSession) -> tuple[User, str]:
    raw_password = "StrongPassword123!"
    hashed = PasswordHelper().hash(raw_password)
    user = User(
        email="auth_user@example.com",
        hashed_password=hashed,
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user, raw_password


async def test_auth_login_sets_cookie_and_grants_api_access(
    raw_client: AsyncClient, login_user: tuple[User, str]
):
    user, password = login_user

    # 1. До входа доступ к API закрыт
    unauth = await raw_client.get(
        "/api/focuses", params={"year": 2026, "month": 11}
    )
    assert unauth.status_code == 401

    # 2. Вход по email/password (OAuth2PasswordRequestForm использует поле username)
    login_resp = await raw_client.post(
        "/auth/login",
        data={"username": user.email, "password": password},
    )
    assert login_resp.status_code in (200, 204)
    assert "focus_auth" in raw_client.cookies

    # 3. Запрос с полученной cookie focus_auth проходит авторизацию
    authed_resp = await raw_client.get(
        "/api/focuses", params={"year": 2026, "month": 11}
    )
    assert authed_resp.status_code == 200
    assert authed_resp.json() == []

    # 4. Выход очищает cookie focus_auth
    logout_resp = await raw_client.post("/auth/logout")
    assert logout_resp.status_code in (200, 204)

    after_logout = await raw_client.get(
        "/api/focuses", params={"year": 2026, "month": 11}
    )
    assert after_logout.status_code == 401


async def test_auth_login_rejects_wrong_password(
    raw_client: AsyncClient, login_user: tuple[User, str]
):
    user, _ = login_user
    resp = await raw_client.post(
        "/auth/login",
        data={"username": user.email, "password": "WrongPassword!"},
    )
    assert resp.status_code == 400
    assert "focus_auth" not in raw_client.cookies


async def test_oauth_authorize_endpoints_return_urls(raw_client: AsyncClient):
    google_resp = await raw_client.get("/auth/google/authorize")
    assert google_resp.status_code == 200
    assert "authorization_url" in google_resp.json()
    assert google_resp.json()["authorization_url"].startswith(
        "https://accounts.google.com/"
    )

    yandex_resp = await raw_client.get("/auth/yandex/authorize")
    assert yandex_resp.status_code == 200
    assert "authorization_url" in yandex_resp.json()
    assert yandex_resp.json()["authorization_url"].startswith(
        "https://yandex.ru"
    )