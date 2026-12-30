"""Блокирует любые действия, пока пользователь не дал согласие."""

import logging

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, TelegramObject

from app.bot.texts import POLICY_TEXT

log = logging.getLogger("consent")


class ConsentMiddleware(BaseMiddleware):
    """Пока consent_given=False — разрешает только:
    - consent:accept / consent:show
    - doc:show:* (просмотр документов)
    - menu:documents (раздел документов)
    Всё остальное блокируется и показывается экран согласия.
    """

    async def __call__(self, handler, event: TelegramObject, data: dict):
        user = data.get("user")

        if isinstance(event, CallbackQuery) and user and not user.consent_given:
            data_str = event.data or ""
            allowed = (
                data_str.startswith("consent:")
                or data_str.startswith("doc:")
                or data_str == "menu:documents"
            )
            if not allowed:
                await event.answer(
                    "⚠️ Сначала дайте согласие на обработку данных",
                    show_alert=True,
                )
                # Показываем экран согласия заново
                from app.bot.keyboards.main import consent_keyboard
                try:
                    await event.message.answer(
                        POLICY_TEXT, reply_markup=consent_keyboard()
                    )
                except Exception as e:
                    log.warning("Не удалось показать экран согласия: %s", e)
                return  # прерываем цепочку

        return await handler(event, data)
