from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def choice_keyboard(idx: int, choices: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, c in enumerate(choices):
        kb.row(
            InlineKeyboardButton(
                text=c, callback_data=f"field_choice:{idx}:{i}"
            )
        )
    kb.row(InlineKeyboardButton(text="❌ Отменить", callback_data="order:cancel"))
    return kb.as_markup()


def multi_keyboard(
    idx: int, choices: list[str], selected: set[int]
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, c in enumerate(choices):
        mark = "✅ " if i in selected else ""
        kb.row(
            InlineKeyboardButton(
                text=f"{mark}{c}", callback_data=f"field_multi:{idx}:{i}"
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="➡️ Готово", callback_data=f"field_multi_done:{idx}"
        )
    )
    kb.row(InlineKeyboardButton(text="❌ Отменить", callback_data="order:cancel"))
    return kb.as_markup()

def subscription_use_keyboard() -> InlineKeyboardMarkup:
    """Кнопка «Списать из абонемента» на предпросмотре."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="💳 Списать из абонемента (0 ₽)",
        callback_data="order:use_subscription",
    ))
    return kb.as_markup()
