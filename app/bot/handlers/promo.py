"""Промокоды: применение из меню и из предпросмотра."""

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.bot.states import OrderStates, PromoStates
from app.services.promo import PromoError, validate_promo

router = Router(name="promo")
log = logging.getLogger("promo")


def _input_keyboard(back_cb: str, back_text: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=back_text, callback_data=back_cb)],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="promo:cancel")],
    ])


@router.callback_query(F.data == "menu:promo")
async def start_promo_from_menu(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    data = await state.get_data()
    in_order = bool(data.get("template_id"))

    await state.set_state(PromoStates.entering_code)

    if in_order:
        kb = _input_keyboard("promo:back_to_order", "🔙 К заказу")
    else:
        kb = _input_keyboard("promo:cancel", "🏠 В главное меню")

    try:
        await callback.message.edit_text(
            "🎟 <b>Введите промокод</b>\n\n"
            "Отправьте код одним сообщением.\n"
            "Например: <code>LOVE10</code>",
            reply_markup=kb,
        )
    except Exception:
        await callback.message.answer(
            "🎟 <b>Введите промокод</b>:", reply_markup=kb
        )
    await callback.answer()


@router.callback_query(F.data == "promo:apply_in_preview")
async def apply_promo_in_preview(
    callback: CallbackQuery, state: FSMContext
):
    await state.set_state(PromoStates.entering_code)
    await callback.message.answer(
        "🎟 <b>Введите промокод</b> одним сообщением:",
        reply_markup=_input_keyboard(
            "promo:back_to_order", "🔙 Вернуться к заказу"
        ),
    )
    await callback.answer()


@router.callback_query(F.data == "promo:back_to_order")
async def back_to_order(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await callback.answer()
    data = await state.get_data()
    if data.get("template_id"):
        await state.set_state(OrderStates.preview)
        try:
            from app.bot.handlers.order import show_preview
            await show_preview(callback, state, session)
        except Exception as e:
            log.exception("show_preview failed: %s", e)
            await callback.message.answer(
                "Не удалось показать предпросмотр. Начните заново.",
            )
    else:
        await state.clear()
        await callback.message.answer(
            "Возврат в меню.",
            reply_markup=await get_main_menu_keyboard(session),
        )


@router.callback_query(F.data == "promo:cancel")
async def cancel_promo(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await state.clear()
    try:
        await callback.message.edit_text(
            "❌ Промокод не введён.\n\nВыберите действие:",
            reply_markup=await get_main_menu_keyboard(session),
        )
    except Exception:
        await callback.message.answer(
            "❌ Промокод не введён.",
            reply_markup=await get_main_menu_keyboard(session),
        )
    await callback.answer()


@router.message(PromoStates.entering_code)
async def process_promo_code(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user,
):
    code = (message.text or "").strip().upper()
    if not code:
        await message.answer(
            "❌ Промокод не может быть пустым:",
            reply_markup=_input_keyboard("promo:cancel", "❌ Отмена"),
        )
        return

    data = await state.get_data()
    template_id = data.get("template_id")
    occasion = data.get("template_occasion")
    in_order = bool(template_id)

    try:
        promo = await validate_promo(
            session, code,
            template_id=template_id,
            occasion=occasion,
        )
    except PromoError as e:
        await message.answer(
            f"❌ {e}\n\nПопробуйте снова:",
            reply_markup=_input_keyboard("promo:cancel", "❌ Отмена"),
        )
        return

    await state.update_data(
        pending_promo_code=promo.code,
        pending_discount_percent=promo.discount_percent,
    )

    if in_order:
        # Возвращаемся в предпросмотр заказа
        await state.set_state(OrderStates.preview)
        try:
            from app.bot.handlers.order import show_preview
            await show_preview(message, state, session)
        except Exception as e:
            log.exception("show_preview failed: %s", e)
            await message.answer(
                "✅ Промокод применён, но не удалось показать "
                "предпросмотр.\n\n"
                "Вернитесь в меню и проверьте заказ.",
                reply_markup=await get_main_menu_keyboard(session),
            )
    else:
        # Из главного меню — просто активируем
        await state.set_state(OrderStates.choosing_occasion)
        await message.answer(
            f"✅ <b>Промокод активирован!</b>\n\n"
            f"Код: <code>{promo.code}</code>\n"
            f"Скидка: <b>{promo.discount_percent}%</b>\n\n"
            "Применится автоматически при следующем заказе.",
            reply_markup=await get_main_menu_keyboard(session),
        )
