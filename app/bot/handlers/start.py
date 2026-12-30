from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.bot.keyboards.main import consent_keyboard
from app.bot.texts import POLICY_TEXT
from app.bot.states import ConsentStates, OrderStates
from app.config import settings
from app.models import User

router = Router(name="start")




def _is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    user: User,
    command: CommandObject,
    session,
):
    await state.clear()

    # Реферальный deep-link
    if command.args and command.args.startswith("ref_"):
        args = command.args[4:]
        referrer_str = args
        source = None
        if "utm_" in args:
            parts = args.split("utm_", 1)
            referrer_str = parts[0]
            if len(parts) > 1 and parts[1]:
                source = "utm_" + parts[1][:32]
        try:
            referrer_tg_id = int(referrer_str)
            from app.services.referral import bind_referrer
            await bind_referrer(session, user, referrer_tg_id)
            if source and not user.source:
                user.source = source
                await session.flush()
        except (ValueError, IndexError):
            pass
    elif command.args and command.args.startswith("utm_"):
        if not user.source:
            user.source = command.args[:64]
            await session.flush()

    if user.consent_given:
        kb = await get_main_menu_keyboard(session)
        await message.answer(
            f"С возвращением, <b>{message.from_user.first_name}</b>! 👋\n"
            "Выберите повод для открытки:",
            reply_markup=kb,
        )
        await state.set_state(OrderStates.choosing_occasion)
        return

    await message.answer(POLICY_TEXT, reply_markup=consent_keyboard())
    await state.set_state(ConsentStates.waiting)


@router.callback_query(F.data == "consent:accept", ConsentStates.waiting)
async def process_consent(
    callback: CallbackQuery, state: FSMContext, user: User, session
):
    user.consent_given = True
    user.consent_given_at = datetime.now(timezone.utc)
    await session.flush()

    kb = await get_main_menu_keyboard(session)
    if _is_admin(callback.from_user.id):
        from aiogram.types import InlineKeyboardButton
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        builder = InlineKeyboardBuilder.from_markup(kb)
        builder.row(InlineKeyboardButton(
            text="🛠 Админка", callback_data="admin:main"
        ))
        kb = builder.as_markup()

    await callback.message.edit_text(
        "✅ Спасибо! Согласие зафиксировано.\n\n"
        "<b>Выберите повод для открытки:</b>",
        reply_markup=kb,
    )
    await state.set_state(OrderStates.choosing_occasion)
    await callback.answer("Согласие принято")


@router.callback_query(F.data == "doc:privacy")
async def show_privacy_old(callback: CallbackQuery):
    """Старый callback — редирект на новый."""
    await callback.answer()
    await callback.message.answer(
        "📄 Раздел «Документы» доступен в главном меню.",
        reply_markup=await get_main_menu_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message, session):
    await message.answer(
        "❓ <b>Помощь</b>\n\n"
        "Используйте кнопки в главном меню для навигации.\n\n"
        "Разделы: «❓ Помощь», «📄 Документы», «📦 Мои заказы».",
        reply_markup=await get_main_menu_keyboard(session),
    )


@router.callback_query(F.data == "consent:show")
async def show_consent_again(callback: CallbackQuery, state: FSMContext, user: User):
    """Показать экран согласия (если пользователь где-то обошёл)."""
    await callback.answer()
    await state.set_state(ConsentStates.waiting)
    try:
        await callback.message.edit_text(
            POLICY_TEXT, reply_markup=consent_keyboard()
        )
    except Exception:
        await callback.message.answer(
            POLICY_TEXT, reply_markup=consent_keyboard()
        )
