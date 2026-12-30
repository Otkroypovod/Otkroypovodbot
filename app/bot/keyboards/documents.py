from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def documents_main_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="📄 Политика конфиденциальности",
        callback_data="doc:show:privacy",
    ))
    kb.row(InlineKeyboardButton(
        text="📄 Публичная оферта",
        callback_data="doc:show:offer",
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def document_back_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="← К документам", callback_data="menu:documents"
    ))
    kb.row(InlineKeyboardButton(
        text="🏠 В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()
