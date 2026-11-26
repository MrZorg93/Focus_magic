from fastapi import FastAPI, Request, status
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import analytics, auth, focuses
from app.api.v1.auth import backend, fastapi_users, google_client, yandex_client
from app.core.config import get_settings
from app.pages import RequiresLoginException, router as pages_router

settings = get_settings()

app = FastAPI(title="Focus Cascade")

# 1. Статика
app.mount("/static", StaticFiles(directory="app/static", check_dir=False), name="static")

# 2. API Роутеры
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(focuses.router, prefix="/api/focuses", tags=["focuses"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])

# 3. OAuth Роутеры (Google, Yandex)
for client, prefix in ((google_client, "google"), (yandex_client, "yandex")):
    app.include_router(
        fastapi_users.get_oauth_router(
            oauth_client=client,
            backend=backend,
            state_secret=settings.SECRET_KEY,
            associate_by_email=True,
        ),
        prefix=f"/auth/{prefix}",
        tags=["auth"],
    )

# 4. Веб-роутеры (SSR) — корневой "/" уже внутри pages_router
app.include_router(pages_router)


# 5. Перехватчик при отсутствии авторизации на HTML-страницах
@app.exception_handler(RequiresLoginException)
async def requires_login_handler(request: Request, exc: RequiresLoginException):
    return RedirectResponse(
        url=f"/login?next={request.url.path}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
