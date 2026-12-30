from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def subscription_main_keyboard(packs: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for pack in packs:
        kb.row(InlineKeyboardButton(
            text=(
                f"{pack.emoji} {pack.title} — "
                f"{pack.count} шт. за {int(pack.amount)} ₽"
            ),
            callback_data=f"sub:buy:{pack.code}",
        ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def subscription_confirm_keyboard(pack_code: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="💳 Оформить (оплата скоро)",
        callback_data=f"sub:confirm:{pack_code}",
    ))
    kb.row(InlineKeyboardButton(
        text="← Отмена", callback_data="sub:main"
    ))
    return kb.as_markup()
