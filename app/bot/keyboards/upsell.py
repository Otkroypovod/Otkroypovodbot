from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def upsell_keyboard() -> InlineKeyboardMarkup:
    """Кнопка «Купить пакет со скидкой» под предпросмотром."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="💳 Купить пакет со скидкой",
        callback_data="menu:subscription",
    ))
    return kb.as_markup()
