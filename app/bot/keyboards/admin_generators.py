from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def generators_list_keyboard(gens: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for g in gens:
        status = "✅" if g["is_active"] else "⏸"
        default_mark = "⭐ " if g["is_default"] else ""
        kb.row(InlineKeyboardButton(
            text=(
                f"{status} {default_mark}{g['title']} "
                f"[{g['occasion']}]"
            ),
            callback_data=f"gen:view:{g['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="➕ Добавить генератор", callback_data="gen:add"
    ))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="admin:main"))
    return kb.as_markup()


def generator_actions_keyboard(
    gen_id: int, is_active: bool, is_default: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle = "⏸ Выключить" if is_active else "✅ Включить"
    kb.row(
        InlineKeyboardButton(
            text="✏️ Название",
            callback_data=f"gen:edit_title:{gen_id}",
        ),
        InlineKeyboardButton(
            text="📝 Описание",
            callback_data=f"gen:edit_desc:{gen_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="📄 Заменить HTML",
        callback_data=f"gen:upload_html:{gen_id}",
    ))
    if not is_default:
        kb.row(InlineKeyboardButton(
            text="⭐ Сделать дефолтным для категории",
            callback_data=f"gen:set_default:{gen_id}",
        ))
    else:
        kb.row(InlineKeyboardButton(
            text="⭐ Дефолтный (нажмите, чтобы снять)",
            callback_data=f"gen:unset_default:{gen_id}",
        ))
    kb.row(
        InlineKeyboardButton(
            text=toggle,
            callback_data=f"gen:toggle:{gen_id}",
        ),
        InlineKeyboardButton(
            text="🗑 Удалить",
            callback_data=f"gen:delete:{gen_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:generators_list"
    ))
    return kb.as_markup()


def generator_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:generators_list"
    ))
    return kb.as_markup()


def generator_occasions_keyboard(sections) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for s in sections:
        kb.row(InlineKeyboardButton(
            text=s.title,
            callback_data=f"gen:new_occasion:{s.code}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Отмена", callback_data="admin:generators_list"
    ))
    return kb.as_markup()


def confirm_delete_generator_keyboard(gen_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, удалить",
            callback_data=f"gen:confirm_delete:{gen_id}",
        ),
        InlineKeyboardButton(
            text="← Отмена", callback_data=f"gen:view:{gen_id}"
        ),
    )
    return kb.as_markup()
