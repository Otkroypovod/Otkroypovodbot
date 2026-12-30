"""Раздел «Удаление всех данных пользователя»."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.models import User
from app.services.data_deletion import delete_all_user_data

router = Router(name="delete_data")


def _confirm_keyboard():
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton if False else __import__(
            "aiogram.types", fromlist=["InlineKeyboardButton"]
        ).InlineKeyboardButton(
            text="🗑 Да, удалить всё",
            callback_data="delete_data:confirm",
        ),
        __import__(
            "aiogram.types", fromlist=["InlineKeyboardButton"]
        ).InlineKeyboardButton(
            text="← Отмена", callback_data="menu:main",
        ),
    )
    return kb.as_markup()


@router.callback_query(F.data == "menu:delete_all_data")
async def show_delete_info(callback: CallbackQuery, user: User):
    await callback.answer()

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🗑 Да, удалить всё",
            callback_data="delete_data:confirm",
        )],
        [InlineKeyboardButton(
            text="← Отмена", callback_data="menu:main",
        )],
    ])

    await callback.message.answer(
        "🗑 <b>Удаление всех данных</b>\n\n"
        "Будут удалены <b>навсегда</b>:\n"
        "• 📦 Все ваши заказы\n"
        "• 🎨 Все созданные открытки и ответы получателей\n"
        "• ⏰ Все напоминания\n"
        "• ⭐ Ваши отзывы\n"
        "• 💳 История абонемента\n"
        "• 👥 Реферальные связи\n"
        "• 📄 Профиль (имя, username)\n\n"
        "⚠️ <b>Действие необратимо.</b>\n\n"
        "После удаления вы сможете пользоваться ботом заново "
        "(понадобится согласие на обработку ПД).",
        reply_markup=kb,
    )


@router.callback_query(F.data == "delete_data:confirm")
async def do_delete_all(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer("Удаляю...")

    try:
        stats = await delete_all_user_data(session, user)
        await session.commit()
    except Exception as e:
        await callback.message.answer(
            f"❌ Ошибка удаления: {e}\n\nПопробуйте позже."
        )
        return

    await state.clear()

    total = sum(stats.values())
    details = []
    if stats["orders"]:
        details.append(f"📦 Заказов: {stats['orders']}")
    if stats["webapp_cards"]:
        details.append(f"🎨 Открыток: {stats['webapp_cards']}")
    if stats["responses"]:
        details.append(f"💌 Ответов: {stats['responses']}")
    if stats["reminders"]:
        details.append(f"⏰ Напоминаний: {stats['reminders']}")
    if stats["reviews"]:
        details.append(f"⭐ Отзывов: {stats['reviews']}")
    if stats["subscriptions"]:
        details.append(f"💳 Абонементов: {stats['subscriptions']}")
    if stats["referrals"]:
        details.append(f"👥 Рефералов: {stats['referrals']}")

    await callback.message.answer(
        "✅ <b>Все данные удалены</b>\n\n"
        + "\n".join(details)
        + ("\n\n" if details else "")
        + "Ваш профиль обнулён. Можете пользоваться ботом заново — "
        "при следующем /start потребуется согласие на обработку ПД.",
        reply_markup=None,
    )
