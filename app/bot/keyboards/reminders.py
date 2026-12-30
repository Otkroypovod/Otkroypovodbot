from datetime import datetime

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def reminders_list_keyboard(reminders: list[dict]) -> InlineKeyboardMarkup:
    """Список активных напоминаний."""
    kb = InlineKeyboardBuilder()
    for r in reminders:
        # "15.12 10:00 · ДР Маши"
        try:
            dt = datetime.fromisoformat(r["remind_at"])
            label = dt.strftime("%d.%m %H:%M")
        except (ValueError, TypeError):
            label = "—"
        kb.row(
            InlineKeyboardButton(
                text=f"🔔 {label} · {r['title']}",
                callback_data=f"reminder_view:{r['id']}",
            )
        )
    kb.row(InlineKeyboardButton(
        text="➕ Создать напоминание", callback_data="reminder:add"
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def no_reminders_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="➕ Создать напоминание", callback_data="reminder:add"
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def reminder_item_keyboard(reminder_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить напоминание",
        callback_data=f"reminder_delete:{reminder_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К напоминаниям", callback_data="menu:reminders"
    ))
    return kb.as_markup()


def reminder_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="menu:reminders"
    ))
    return kb.as_markup()


def reminder_skip_text_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="⏭ Пропустить", callback_data="reminder:skip_text"
    ))
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="menu:reminders"
    ))
    return kb.as_markup()


def sent_reminder_keyboard(reminder_id: int) -> InlineKeyboardMarkup:
    """Кнопки в момент отправки напоминания."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🎨 Создать открытку", callback_data="menu:main"
    ))
    kb.row(InlineKeyboardButton(
        text="✅ Понятно", callback_data=f"reminder_dismiss:{reminder_id}"
    ))
    return kb.as_markup()
