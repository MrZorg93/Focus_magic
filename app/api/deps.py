from fastapi import Depends

from app.api.v1.auth import fastapi_users
from app.core.database import get_async_session

current_user = fastapi_users.current_user(active=True)

__all__ = ["get_async_session", "current_user"]