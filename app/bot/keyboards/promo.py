from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def promo_enter_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="promo:cancel"))
    return kb.as_markup()


def promo_apply_in_preview_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🎟 Применить промокод", callback_data="promo:apply_in_preview"
    ))
    return kb.as_markup()


def promo_in_preview_active_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🗑 Убрать промокод", callback_data="promo:remove_in_preview"
    ))
    return kb.as_markup()