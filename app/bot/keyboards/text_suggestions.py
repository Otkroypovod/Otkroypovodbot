from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def suggest_button_keyboard() -> InlineKeyboardMarkup:
    """Кнопка «Готовые фразы» рядом с «Отменить»."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="💡 Готовые фразы", callback_data="text_suggest:open"
    ))
    kb.row(InlineKeyboardButton(
        text="❌ Отменить", callback_data="order:cancel"
    ))
    return kb.as_markup()


def suggestions_list_keyboard(templates: list[str]) -> InlineKeyboardMarkup:
    """Список готовых фраз — кнопка на каждую."""
    kb = InlineKeyboardBuilder()
    for i, t in enumerate(templates):
        # Показываем начало фразы + многоточие
        preview = t[:60].strip() + ("…" if len(t) > 60 else "")
        kb.row(InlineKeyboardButton(
            text=f"{i + 1}. {preview}",
            callback_data=f"text_apply:{i}",
        ))
    kb.row(InlineKeyboardButton(
        text="✏️ Напишу свой", callback_data="text_manual"
    ))
    return kb.as_markup()


def apply_preview_keyboard() -> InlineKeyboardMarkup:
    """Превью выбранной фразы."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✅ Использовать",
        callback_data="text_use_this",
    ))
    kb.row(InlineKeyboardButton(
        text="🔄 Другая фраза",
        callback_data="text_suggest:open",
    ))
    kb.row(InlineKeyboardButton(
        text="✏️ Напишу свой",
        callback_data="text_manual",
    ))
    return kb.as_markup()
