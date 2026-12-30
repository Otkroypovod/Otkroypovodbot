"""Раздел «Реферальная программа»."""

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.referral import (
    back_to_referral_keyboard,
    referral_main_keyboard,
)
from app.config import settings
from app.models import User
from app.services.referral import get_referral_stats

router = Router(name="referral")


def _get_bot_username() -> str:
    try:
        from app.bot_username import BOT_USERNAME
        return BOT_USERNAME
    except ImportError:
        return "otkroypovodbot"


@router.callback_query(F.data == "menu:referral")
async def show_referral(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    bot_username = _get_bot_username()
    ref_link = f"https://t.me/{bot_username}?start=ref_{user.tg_id}"

    stats = await get_referral_stats(session, user)
    reward = settings.referral_reward_postcards

    # UTM-варианты ссылки
    ref_link_vk = f"{ref_link}utm_vk"
    ref_link_inst = f"{ref_link}utm_inst"
    ref_link_tg = f"{ref_link}utm_tg"

    text = (
        "👥 <b>Реферальная программа</b>\n\n"
        f"Приглашайте друзей и получайте "
        f"<b>+{reward} открытку</b> в абонемент за каждого, "
        "кто сделает первую оплату.\n\n"

        "<b>Ваша ссылка:</b>\n"
        f"<code>{ref_link}</code>\n\n"

        "<b>С UTM-метками (для аналитики):</b>\n"
        f"• ВК: <code>{ref_link_vk}</code>\n"
        f"• Instagram: <code>{ref_link_inst}</code>\n"
        f"• Telegram: <code>{ref_link_tg}</code>\n\n"

        "<b>Ваша статистика:</b>\n"
        f"• Пришло по ссылке: <b>{stats['invited_total']}</b>\n"
        f"• Оплатили: <b>{stats['invited_paid']}</b>\n"
        f"• Заработано открыток: <b>{stats['total_reward']}</b>\n"
    )

    if stats["invited_paid"] > 0:
        text += (
            f"\n💡 Открытки можно потратить при оформлении заказа — "
            "нажмите «💳 Списать из абонемента» на предпросмотре."
        )

    await callback.message.answer(
        text, reply_markup=referral_main_keyboard(ref_link)
    )


@router.callback_query(F.data == "ref:copy_link")
async def copy_link(callback: CallbackQuery, user: User):
    await callback.answer()
    bot_username = _get_bot_username()
    ref_link = f"https://t.me/{bot_username}?start=ref_{user.tg_id}"

    # Отправляем новым сообщением, чтобы удобно копировать
    await callback.message.answer(
        f"📋 Ваша реферальная ссылка:\n\n"
        f"<code>{ref_link}</code>\n\n"
        "Нажмите на неё, чтобы скопировать.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📤 Поделиться",
                switch_inline_query=f"Попробуй этот бот: {ref_link}",
            )],
        ]),
    )
