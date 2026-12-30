from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def referral_main_keyboard(ref_link: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="📤 Поделиться ссылкой",
        switch_inline_query=(
            "Привет! Попробуй этот бот — здесь классные интерактивные "
            f"открытки: {ref_link}"
        ),
    ))
    kb.row(InlineKeyboardButton(
        text="📋 Скопировать ссылку",
        callback_data="ref:copy_link",
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def back_to_referral_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="← К программе", callback_data="menu:referral"
    ))
    return kb.as_markup()
