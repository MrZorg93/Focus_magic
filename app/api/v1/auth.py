# FastAPI-Users + OAuth (Google, Yandex)
from fastapi import APIRouter
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import (
    AuthenticationBackend,
    CookieTransport,
    JWTStrategy,
)
from httpx_oauth.clients.google import GoogleOAuth2

from app.core.config import get_settings
from app.core.oauth_yandex import YandexOAuth2
from app.core.user_manager import get_user_manager  # проверьте ваш путь к get_user_manager
from app.models.user import User

settings = get_settings()

google_client = GoogleOAuth2(
    settings.GOOGLE_CLIENT_ID,
    settings.GOOGLE_CLIENT_SECRET,
)
yandex_client = YandexOAuth2(
    settings.YANDEX_CLIENT_ID,
    settings.YANDEX_CLIENT_SECRET,
)

# Cookie живет 7 дней, samesite="lax" обязателен для корректного редиректа после OAuth
cookie_transport = CookieTransport(
    cookie_name="focus_auth",
    cookie_max_age=60 * 60 * 24 * 7,
    cookie_samesite="lax",
    cookie_secure=settings.COOKIE_SECURE,
)


def get_jwt_strategy() -> JWTStrategy:
    return JWTStrategy(
        secret=settings.SECRET_KEY,
        lifetime_seconds=60 * 60 * 24 * 7,
    )


backend = AuthenticationBackend(
    name="cookie",
    transport=cookie_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[User, int](get_user_manager, [backend])

# Роутер базовой авторизации (нужен для app.include_router(auth.router, prefix="/auth") в main.py)
router = APIRouter()
router.include_router(fastapi_users.get_auth_router(backend))
