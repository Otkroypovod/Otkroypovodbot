from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MenuSection


async def get_main_menu_keyboard(session: AsyncSession) -> InlineKeyboardMarkup:
    """Главное меню: только корневые разделы."""
    result = await session.execute(
        select(MenuSection)
        .where(MenuSection.is_active.is_(True))
        .where(MenuSection.parent_code.is_(None))
        .where(MenuSection.code.like("%_v2"))
        .order_by(MenuSection.sort_order, MenuSection.id)
    )
    sections = result.scalars().all()
    return build_main_menu_keyboard(sections)


def build_main_menu_keyboard(sections) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for s in sections:
        kb.row(InlineKeyboardButton(
            text=s.title, callback_data=f"section:{s.code}",
        ))
    # Сервисные
    kb.row(
        InlineKeyboardButton(text="📦 Мои заказы", callback_data="menu:orders"),
        InlineKeyboardButton(text="🎨 Мои открытки", callback_data="menu:my_cards"),
    )
    kb.row(
        InlineKeyboardButton(text="⏰ Напоминания", callback_data="menu:reminders"),
        InlineKeyboardButton(text="⭐ Отзывы", callback_data="menu:reviews"),
    )
    kb.row(
        InlineKeyboardButton(text="💳 Абонемент", callback_data="menu:subscription"),
        InlineKeyboardButton(text="🎟 Промокод", callback_data="menu:promo"),
    )
    kb.row(
        InlineKeyboardButton(text="👥 Пригласить друга", callback_data="menu:referral"),
        InlineKeyboardButton(text="❓ Помощь", callback_data="menu:help"),
    )
    kb.row(
        InlineKeyboardButton(text="📄 Документы", callback_data="menu:documents"),
        InlineKeyboardButton(text="🗑 Удалить данные", callback_data="menu:delete_all_data"),
    )
    return kb.as_markup()


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Fallback — минимальное меню."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🎂 День рождения", callback_data="section:birthday_v2"
    ))
    kb.row(InlineKeyboardButton(
        text="💞 Романтика", callback_data="section:romance_v2"
    ))
    return kb.as_markup()


# ============ Экран раздела ============

async def get_section_screen_keyboard(
    session: AsyncSession, section_code: str
) -> InlineKeyboardMarkup:
    """Экран раздела: либо дети, либо «Создать»."""
    kb = InlineKeyboardBuilder()

    # Дети
    children = (await session.execute(
        select(MenuSection)
        .where(MenuSection.parent_code == section_code)
        .where(MenuSection.is_active.is_(True))
        .order_by(MenuSection.sort_order, MenuSection.id)
    )).scalars().all()

    if children:
        for c in children:
            kb.row(InlineKeyboardButton(
                text=f"{c.title}",
                callback_data=f"section:{c.code}",
            ))
    else:
        # Нет детей — предлагаем создать
        kb.row(InlineKeyboardButton(
            text="✨ Создать открытку",
            callback_data=f"create:{section_code}",
        ))

    kb.row(InlineKeyboardButton(
        text="🏷 Применить промокод", callback_data="menu:promo"
    ))
    kb.row(InlineKeyboardButton(
        text="⬅ На главную", callback_data="menu:main"
    ))
    return kb.as_markup()


# ============ Список шаблонов ============

def templates_list_keyboard(
    templates, occasion_code, generator_filename=None
) -> InlineKeyboardMarkup:
    from app.config import settings
    from aiogram.types import WebAppInfo

    kb = InlineKeyboardBuilder()

    if generator_filename and settings.web_base_url.startswith("https://"):
        gen_url = (
            f"{settings.web_base_url}/static/generators/"
            f"{generator_filename}?occasion={occasion_code}"
        )
        kb.row(InlineKeyboardButton(
            text="✨ Создать открытку",
            web_app=WebAppInfo(url=gen_url),
        ))

    for t in templates:
        kb.row(InlineKeyboardButton(
            text=f"{t['title']} — {int(t['price'])} ₽",
            callback_data=f"template:show:{t['id']}",
        ))

    kb.row(InlineKeyboardButton(
        text="⬅ На главную", callback_data="menu:main"
    ))
    return kb.as_markup()


def template_card_keyboard(template_id, occasion_code) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✏️ Сформировать открытку",
        callback_data=f"template:start:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data=f"section:{occasion_code}"
    ))
    return kb.as_markup()


def cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отменить", callback_data="order:cancel"
    ))
    return kb.as_markup()


def preview_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✅ Всё верно", callback_data="order:confirm"
    ))
    kb.row(
        InlineKeyboardButton(
            text="🔄 Заполнить заново", callback_data="order:restart"
        ),
        InlineKeyboardButton(
            text="❌ Отменить", callback_data="order:cancel"
        ),
    )
    return kb.as_markup()


def party_group_keyboard() -> InlineKeyboardMarkup:
    """Старая клавиатура — оставлена для совместимости."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🍻 Сбор на пьянку", callback_data="occasion_old:party"
    ))
    kb.row(InlineKeyboardButton(
        text="🍺 День пива", callback_data="occasion_old:beer_day"
    ))
    kb.row(InlineKeyboardButton(
        text="🏠 На главную", callback_data="menu:main"
    ))
    return kb.as_markup()


def holidays_group_keyboard() -> InlineKeyboardMarkup:
    """Старая клавиатура — оставлена для совместимости."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🎄 Новый год", callback_data="occasion_old:new_year"
    ))
    kb.row(InlineKeyboardButton(
        text="🎖 23 февраля", callback_data="occasion_old:defender_day"
    ))
    kb.row(InlineKeyboardButton(
        text="🌷 8 марта", callback_data="occasion_old:march8"
    ))
    kb.row(InlineKeyboardButton(
        text="🎗 9 мая", callback_data="occasion_old:may9"
    ))
    kb.row(InlineKeyboardButton(
        text="🏠 На главную", callback_data="menu:main"
    ))
    return kb.as_markup()
