"""Навигация по меню v2: выбор повода → сразу WebApp-конструктор."""

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.bot.states import OrderStates
from app.catalog.generator_config import get_generator_config
from app.config import settings
from app.models import MenuSection

router = Router(name="menu_v2")
log = logging.getLogger("menu_v2")


@router.callback_query(F.data == "menu:main")
async def show_main_menu(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await state.set_state(OrderStates.choosing_occasion)
    try:
        await callback.message.edit_text(
            "🎨 <b>Выберите повод:</b>",
            reply_markup=await get_main_menu_keyboard(session),
        )
    except Exception:
        await callback.message.answer(
            "🎨 <b>Выберите повод:</b>",
            reply_markup=await get_main_menu_keyboard(session),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("section:"))
async def show_section(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    code = callback.data.split(":", 1)[1]

    section = (await session.execute(
        select(MenuSection).where(MenuSection.code == code)
    )).scalar_one_or_none()

    if section is None or not section.is_active:
        await callback.answer("Раздел недоступен", show_alert=True)
        return

    # Есть ли дети?
    children = (await session.execute(
        select(MenuSection)
        .where(MenuSection.parent_code == code)
        .where(MenuSection.is_active.is_(True))
    )).scalars().all()

    if children:
        # Раздел-родитель: подменю
        kb = InlineKeyboardBuilder()
        for c in children:
            kb.row(InlineKeyboardButton(
                text=c.title, callback_data=f"section:{c.code}",
            ))
        kb.row(InlineKeyboardButton(
            text="⬅ На главную", callback_data="menu:main"
        ))
        await callback.message.edit_text(
            f"<b>{section.title}</b>\n\n"
            f"<i>{section.description or 'Выберите:'}</i>",
            reply_markup=kb.as_markup(),
        )
        await callback.answer()
        return

    # Листовой раздел → сразу WebApp-конструктор
    cfg = await get_generator_config(session, code)

    if cfg and settings.web_base_url.startswith("https://"):
        # WebApp-конструктор
        generator_file = cfg.get("generator_file", "universal_v2.html")
        webapp_url = (
            f"{settings.web_base_url}/static/generators/"
            f"{generator_file}?occasion={code}"
        )
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(
            text="🎨 Открыть конструктор",
            web_app=WebAppInfo(url=webapp_url),
        ))
        kb.row(InlineKeyboardButton(
            text="⬅ На главную", callback_data="menu:main"
        ))

        text = (
            f"<b>{section.title}</b>\n\n"
            f"<i>{section.description or ''}</i>\n\n"
            f"💰 Цена: <b>{cfg['price']} ₽</b>"
        )
        await callback.message.edit_text(
            text, reply_markup=kb.as_markup()
        )
    else:
        # Fallback (http или нет конфига) — сообщение
        text = (
            f"<b>{section.title}</b>\n\n"
            f"<i>{section.description or ''}</i>\n\n"
        )
        if cfg:
            text += (
                "⚠️ Конструктор требует HTTPS. "
                "Включите ngrok или деплой на VPS."
            )
        else:
            text += "Этот раздел в разработке."

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="⬅ На главную", callback_data="menu:main"
            )],
        ])
        await callback.message.edit_text(text, reply_markup=kb)

    await callback.answer()
