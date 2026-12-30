from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


class UserMiddleware(BaseMiddleware):
    """Находит пользователя по tg_id. Создаёт при первом визите. Кладёт в data['user']."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession = data["session"]
        tg_user = data.get("event_from_user")

        if tg_user:
            result = await session.execute(
                select(User).where(User.tg_id == tg_user.id)
            )
            user = result.scalar_one_or_none()

            if user is None:
                user = User(
                    tg_id=tg_user.id,
                    username=tg_user.username,
                    first_name=tg_user.first_name,
                )
                session.add(user)
                await session.flush()

            # обновляем имя/username если поменялись
            if user.username != tg_user.username:
                user.username = tg_user.username
            if user.first_name != tg_user.first_name:
                user.first_name = tg_user.first_name

            data["user"] = user

        return await handler(event, data)