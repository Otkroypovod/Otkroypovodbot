from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import (
    get_main_menu_keyboard,
    template_card_keyboard,
    templates_list_keyboard,
)
from app.bot.states import OrderStates
from app.catalog.occasions import get_occasion
from app.models import GeneratorTemplate, PostcardTemplate

router = Router(name="catalog")


@router.callback_query(F.data == "menu:main_old")
async def show_main_menu(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await state.set_state(OrderStates.choosing_occasion)
    try:
        await callback.message.edit_text(
            "🎨 <b>Выберите повод для открытки:</b>",
            reply_markup=await get_main_menu_keyboard(session),
        )
    except Exception:
        # Если не получается edit (старое сообщение) — отправляем новое
        await callback.message.answer(
            "🎨 <b>Выберите повод для открытки:</b>",
            reply_markup=await get_main_menu_keyboard(session),
        )
    await callback.answer()


@router.callback_query(F.data == "occasion:group_party")
async def show_party_group(callback: CallbackQuery):
    await callback.message.edit_text(
        "🍻 <b>Тусовка</b>\n\nВыберите формат:",
        reply_markup=party_group_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "occasion:group_holidays")
async def show_holidays_group(callback: CallbackQuery):
    await callback.message.edit_text(
        "🎊 <b>Праздники</b>\n\nВыберите праздник:",
        reply_markup=holidays_group_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("occasion_old:"))
async def show_templates(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    occasion_code = callback.data.split(":", 1)[1]

    if occasion_code in ("group_party", "group_holidays"):
        return

    occasion = get_occasion(occasion_code)
    if occasion is None:
        await callback.answer("Повод не найден", show_alert=True)
        return

    result = await session.execute(
        select(PostcardTemplate)
        .where(PostcardTemplate.occasion == occasion_code)
        .where(PostcardTemplate.is_active.is_(True))
        .order_by(PostcardTemplate.price)
    )
    templates = result.scalars().all()

    if not templates:
        await callback.message.edit_text(
            f"<b>{occasion['title']}</b>\n\n"
            "Пока нет доступных шаблонов. Заходите позже!",
            reply_markup=await get_main_menu_keyboard(session),
        )
        await callback.answer()
        return

    items = [
        {"id": t.id, "title": t.title, "price": t.price}
        for t in templates
    ]

    # Дефолтный генератор
    gen = (await session.execute(
        select(GeneratorTemplate).where(
            GeneratorTemplate.occasion == occasion_code,
            GeneratorTemplate.is_default.is_(True),
            GeneratorTemplate.is_active.is_(True),
        )
    )).scalar_one_or_none()
    generator_filename = gen.html_file if gen else None

    await state.set_state(OrderStates.viewing_catalog)
    await callback.message.edit_text(
        f"{occasion['title']}\n\n"
        f"<i>{occasion['description']}</i>\n\n"
        "Выберите вариант открытки или создайте свою:",
        reply_markup=templates_list_keyboard(
            items, occasion_code, generator_filename=generator_filename
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("template:show:"))
async def show_template_card(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None or not template.is_active:
        await callback.answer("Шаблон не найден", show_alert=True)
        return

    text = (
        f"<b>{template.title}</b>\n\n"
        f"{template.description}\n\n"
        f"💰 <b>Цена:</b> {int(template.price)} ₽"
    )
    await state.set_state(OrderStates.viewing_template)
    await state.update_data(template_id=template.id, occasion=template.occasion)

    kb = template_card_keyboard(template.id, template.occasion)

    if template.preview_url:
        from aiogram.types import FSInputFile
        from pathlib import Path as _P
        preview_file = _P("." + template.preview_url)
        if preview_file.exists():
            try:
                await callback.message.answer_photo(
                    FSInputFile(str(preview_file)),
                    caption=text,
                    reply_markup=kb,
                )
                try:
                    await callback.message.delete()
                except Exception:
                    pass
                await callback.answer()
                return
            except Exception:
                pass

    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()
