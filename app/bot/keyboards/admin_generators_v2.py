from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def occasions_list_keyboard(gens: list[dict]) -> InlineKeyboardMarkup:
    """Список всех occasion (18)."""
    kb = InlineKeyboardBuilder()
    for g in gens:
        emoji = g.get("meta", {}).get("emoji", "🎨")
        title = g.get("title", g["occasion"])
        price = g.get("price", 0)
        kb.row(InlineKeyboardButton(
            text=f"{emoji} {title} — {price} ₽",
            callback_data=f"admin:gen_occ:view:{g['occasion']}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    return kb.as_markup()


def occasion_card_keyboard(occasion: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="💰 Цена",
            callback_data=f"admin:gen_occ:price:{occasion}",
        ),
        InlineKeyboardButton(
            text="📄 HTML",
            callback_data=f"admin:gen_occ:html:{occasion}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="🎨 Поля (JSON)",
        callback_data=f"admin:gen_occ:fields:{occasion}",
    ))
    kb.row(InlineKeyboardButton(
        text="👁 Показать конфиг",
        callback_data=f"admin:gen_occ:show:{occasion}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Сбросить все override",
        callback_data=f"admin:gen_occ:reset:{occasion}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку",
        callback_data="admin:gen_occasions_list",
    ))
    return kb.as_markup()


def occasion_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:gen_occasions_list"
    ))
    return kb.as_markup()


def confirm_reset_keyboard(occasion: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, сбросить",
            callback_data=f"admin:gen_occ:reset_confirm:{occasion}",
        ),
        InlineKeyboardButton(
            text="← Отмена",
            callback_data=f"admin:gen_occ:view:{occasion}",
        ),
    )
    return kb.as_markup()
