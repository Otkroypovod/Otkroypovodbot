from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def consent_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="📄 Политика конфиденциальности",
            callback_data="doc:show:privacy",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="✅ Согласен на обработку ПД",
            callback_data="consent:accept",
        ),
    )
    return kb.as_markup()