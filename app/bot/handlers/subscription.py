from decimal import Decimal

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard, main_menu_keyboard
from app.bot.keyboards.subscription import (
    subscription_confirm_keyboard,
    subscription_main_keyboard,
)
from app.catalog.packs import get_active_packs, get_pack_by_code
from app.models import Subscription, User

router = Router(name="subscription")


@router.callback_query(F.data == "menu:subscription")
async def show_subscription(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    balance = user.bonus_postcards or 0
    packs = await get_active_packs(session)

    result = await session.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(desc(Subscription.created_at))
        .limit(3)
    )
    history = result.scalars().all()

    text = "💳 <b>Абонемент</b>\n\n"
    if balance > 0:
        text += f"🎁 У вас доступно открыток: <b>{balance}</b>\n\n"
    else:
        text += "У вас пока нет открыток из абонемента.\n\n"

    if packs:
        text += "<b>Пакеты:</b>\n"
        for p in packs:
            text += (
                f"• {p.emoji} <b>{p.title}</b> — "
                f"{p.count} шт. за <b>{int(p.amount)} ₽</b>"
            )
            if p.description:
                text += f" <i>({p.description})</i>"
            text += "\n"
    else:
        text += "Пока нет доступных пакетов. Заходите позже."

    if history:
        text += "\n<b>Последние покупки:</b>\n"
        for h in history:
            date = h.created_at.strftime("%d.%m.%Y")
            text += (
                f"• {date} — {h.pack_title} "
                f"({h.postcards_count} шт.) — {int(h.amount)} ₽\n"
            )

    await callback.message.answer(
        text, reply_markup=subscription_main_keyboard(packs)
    )


@router.callback_query(F.data == "sub:main")
async def back_to_subscription(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await show_subscription(callback, session, user)


@router.callback_query(F.data.startswith("sub:buy:"))
async def buy_pack(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    pack_code = callback.data.split(":")[2]
    pack = await get_pack_by_code(session, pack_code)
    if pack is None or not pack.is_active:
        await callback.message.answer("❌ Пакет не найден")
        return

    text = (
        f"{pack.emoji} <b>Пакет «{pack.title}»</b>\n\n"
        f"📦 Открыток: <b>{pack.count}</b>\n"
        f"💰 Стоимость: <b>{int(pack.amount)} ₽</b>\n"
    )
    if pack.description:
        text += f"✨ {pack.description}\n"
    text += "\n<i>Оплата будет добавлена позже. Сейчас пакет выдаётся сразу.</i>"

    await callback.message.answer(
        text, reply_markup=subscription_confirm_keyboard(pack_code)
    )


@router.callback_query(F.data.startswith("sub:confirm:"))
async def confirm_pack(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()
    pack_code = callback.data.split(":")[2]
    pack = await get_pack_by_code(session, pack_code)
    if pack is None or not pack.is_active:
        await callback.message.answer("❌ Пакет не найден")
        return

    sub = Subscription(
        user_id=user.id,
        pack_code=pack.code,
        pack_title=pack.title,
        postcards_count=pack.count,
        amount=Decimal(str(pack.amount)),
        status="paid",
    )
    session.add(sub)
    user.bonus_postcards = (user.bonus_postcards or 0) + pack.count
    await session.flush()

    await callback.message.answer(
        f"✅ <b>Пакет «{pack.title}» активирован!</b>\n\n"
        f"🎁 Зачислено открыток: <b>{pack.count}</b>\n"
        f"💳 Ваш баланс: <b>{user.bonus_postcards}</b>\n\n"
        "При оформлении заказа нажмите «💳 Списать из абонемента».",
        reply_markup=await get_main_menu_keyboard(session),
    )
