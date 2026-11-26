from fastapi import Depends, Request
from fastapi_users import BaseUserManager, IntegerIDMixin
from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy.ext.asyncio import AsyncSession
from typing import AsyncGenerator

from app.core.config import get_settings
from app.core.database import get_async_session
from app.models.user import OAuthAccount, User

settings = get_settings()


class UserManager(IntegerIDMixin, BaseUserManager[User, int]):
    reset_password_token_secret = settings.SECRET_KEY
    verification_token_secret = settings.SECRET_KEY

    async def on_after_register(self, user: User, request: Request | None = None):
        print(f"Пользователь {user.id} ({user.email}) зарегистрирован.")

    async def on_after_oauth_associate(
            self, user: User, oauth_account: OAuthAccount, request: Request | None = None
    ):
        print(f"OAuth-аккаунт {oauth_account.oauth_name} привязан к пользователю {user.id}.")


async def get_user_db(
        session: AsyncSession = Depends(get_async_session),
) -> AsyncGenerator[SQLAlchemyUserDatabase[User, int], None]:
    # Важно: передаем оба класса (User и OAuthAccount), иначе OAuth не сможет сохранить привязку
    yield SQLAlchemyUserDatabase(session, User, OAuthAccount)


async def get_user_manager(
        user_db: SQLAlchemyUserDatabase[User, int] = Depends(get_user_db),
) -> AsyncGenerator[UserManager, None]:
    yield UserManager(user_db)
