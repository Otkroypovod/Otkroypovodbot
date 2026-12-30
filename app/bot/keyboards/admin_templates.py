"""Клавиатуры для редактора шаблонов."""

import os
from pathlib import Path

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def template_edit_keyboard(
    template_id: int, is_active: bool
) -> InlineKeyboardMarkup:
    """Карточка шаблона с полным набором действий."""
    kb = InlineKeyboardBuilder()
    toggle = "⏸ Скрыть" if is_active else "✅ Показать"
    kb.row(
        InlineKeyboardButton(
            text="✏️ Название",
            callback_data=f"tpl_edit_title:{template_id}",
        ),
        InlineKeyboardButton(
            text="💰 Цена",
            callback_data=f"tpl_edit_price:{template_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="📝 Описание",
        callback_data=f"tpl_edit_desc:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="📁 Категория",
        callback_data=f"tpl_edit_category:{template_id}",
    ))
    kb.row(
        InlineKeyboardButton(
            text="📄 HTML",
            callback_data=f"tpl_edit_html:{template_id}",
        ),
        InlineKeyboardButton(
            text="🎨 Meta JSON",
            callback_data=f"tpl_edit_meta:{template_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="🖼 Превью-картинка",
        callback_data=f"tpl_preview:{template_id}",
    ))
    kb.row(
        InlineKeyboardButton(
            text=toggle,
            callback_data=f"admin:toggle_template:{template_id}",
        ),
        InlineKeyboardButton(
            text="🗑 Удалить",
            callback_data=f"admin:delete_template:{template_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:list_templates"
    ))
    return kb.as_markup()


def template_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:list_templates"
    ))
    return kb.as_markup()


def categories_choice_keyboard(sections) -> InlineKeyboardMarkup:
    """Список категорий (из БД) для смены категории шаблона."""
    kb = InlineKeyboardBuilder()
    for s in sections:
        kb.row(InlineKeyboardButton(
            text=f"{s.title} [{s.code}]",
            callback_data=f"tpl_set_category:{s.code}",
        ))
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:list_templates"
    ))
    return kb.as_markup()


def categories_for_new_keyboard(sections) -> InlineKeyboardMarkup:
    """Список категорий для создания нового шаблона."""
    kb = InlineKeyboardBuilder()
    for s in sections:
        kb.row(InlineKeyboardButton(
            text=s.title,
            callback_data=f"admin:new_occasion:{s.code}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    return kb.as_markup()


def html_files_keyboard(template_id: int, files: list[str]) -> InlineKeyboardMarkup:
    """Список доступных HTML-файлов."""
    kb = InlineKeyboardBuilder()
    for f in files:
        kb.row(InlineKeyboardButton(
            text=f, callback_data=f"tpl_set_html:{template_id}:{f}",
        ))
    kb.row(InlineKeyboardButton(
        text="📤 Загрузить свой HTML",
        callback_data=f"tpl_upload_html:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← Отмена", callback_data=f"admin:edit_template:{template_id}"
    ))
    return kb.as_markup()


def meta_json_keyboard(template_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="📤 Загрузить .json файл",
        callback_data=f"tpl_upload_meta:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Очистить meta",
        callback_data=f"tpl_clear_meta:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← Отмена", callback_data=f"admin:edit_template:{template_id}"
    ))
    return kb.as_markup()


def bulk_actions_keyboard(
    active_count: int, hidden_count: int, total: int
) -> InlineKeyboardMarkup:
    """Массовые действия с шаблонами."""
    kb = InlineKeyboardBuilder()
    if hidden_count > 0:
        kb.row(InlineKeyboardButton(
            text=f"✅ Показать все ({hidden_count} скрыто)",
            callback_data="bulk:show_all",
        ))
    if active_count > 0:
        kb.row(InlineKeyboardButton(
            text=f"⏸ Скрыть все ({active_count} активно)",
            callback_data="bulk:hide_all",
        ))
    kb.row(InlineKeyboardButton(
        text="🔄 Перечитать HTML из папки",
        callback_data="bulk:reload_html",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку шаблонов", callback_data="admin:list_templates"
    ))
    return kb.as_markup()


def confirm_bulk_hide_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🚨 Да, скрыть все",
            callback_data="bulk:hide_all_confirm",
        ),
        InlineKeyboardButton(
            text="← Отмена", callback_data="admin:bulk_actions"
        ),
    )
    return kb.as_markup()


def confirm_bulk_show_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="✅ Да, показать все",
            callback_data="bulk:show_all_confirm",
        ),
        InlineKeyboardButton(
            text="← Отмена", callback_data="admin:bulk_actions"
        ),
    )
    return kb.as_markup()
