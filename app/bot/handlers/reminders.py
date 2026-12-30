from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import main_menu_keyboard
from app.bot.keyboards.reminders import (
    no_reminders_keyboard,
    reminder_cancel_keyboard,
    reminder_item_keyboard,
    reminder_skip_text_keyboard,
    reminders_list_keyboard,
)
from app.bot.states import UserReminderStates
from app.models import User, UserReminder


async def _get_menu_kb():
    """Главное меню из БД (с fallback)."""
    from app.bot.keyboards.catalog import main_menu_keyboard
    from app.database import async_session_factory
    from sqlalchemy import select
    from app.bot.keyboards.catalog import get_main_menu_keyboard
    from app.models import MenuSection
    try:
        async with async_session_factory() as s:
            return await get_main_menu_keyboard(s)
    except Exception:
        return main_menu_keyboard()


router = Router(name="reminders")

MAX_ACTIVE_REMINDERS = 20


# ============ Парсер дат ============

def parse_remind_date(text: str) -> datetime | None:
    """Парсит дату из текста.

    Поддерживает:
      - ДД.ММ.ГГГГ ЧЧ:ММ (например 15.12.2026 18:30)
      - ДД.ММ.ГГГГ (например 15.12.2026, время = 10:00)
      - ДД.ММ (текущий или следующий год, время = 10:00)
    Возвращает datetime в UTC или None.
    """
    text = text.strip()
    now = datetime.now(timezone.utc)

    formats = [
        ("%d.%m.%Y %H:%M", None),
        ("%d.%m.%Y", (10, 0)),
        ("%d.%m", (10, 0)),
    ]

    for fmt, default_time in formats:
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue

        if default_time:
            dt = dt.replace(hour=default_time[0], minute=default_time[1])

        # Если год не указан — текущий или следующий
        if fmt == "%d.%m":
            dt = dt.replace(year=now.year)
            if dt < now.replace(tzinfo=None):
                dt = dt.replace(year=now.year + 1)

        # Считаем, что пользователь ввёл время в своей TZ.
        # Для MVP — считаем что это UTC (упрощение).
        return dt.replace(tzinfo=timezone.utc)

    return None


# ============ Раздел ============

@router.message(Command("reminders"))
async def cmd_reminders(
    message: Message, session: AsyncSession, user: User
):
    await _show_reminders_list(message, session, user, as_new=True)


@router.callback_query(F.data == "menu:reminders")
async def show_reminders(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()
    await _show_reminders_list(callback.message, session, user, as_new=True)


async def _show_reminders_list(
    target, session: AsyncSession, user: User, as_new: bool = False
):
    from sqlalchemy import func

    # Активные напоминания (is_sent=False, в будущем)
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(UserReminder)
        .where(UserReminder.user_id == user.id)
        .where(UserReminder.is_sent.is_(False))
        .where(UserReminder.remind_at > now)
        .order_by(UserReminder.remind_at)
        .limit(20)
    )
    reminders = result.scalars().all()

    if not reminders:
        text = (
            "⏰ <b>Напоминания</b>\n\n"
            "У вас нет активных напоминаний.\n\n"
            "Создайте напоминание о важной дате — я пришлю "
            "сообщение в нужный момент. <b>Бесплатно.</b>"
        )
        await target.answer(text, reply_markup=no_reminders_keyboard())
        return

    items = [
        {
            "id": r.id,
            "title": r.title,
            "remind_at": r.remind_at.isoformat(),
        }
        for r in reminders
    ]

    text = (
        f"⏰ <b>Напоминания</b> ({len(reminders)})\n\n"
        "Я пришлю сообщение в указанное время. "
        "Нажмите на напоминание для деталей.\n\n"
        f"<i>Лимит: {MAX_ACTIVE_REMINDERS} активных</i>"
    )
    await target.answer(text, reply_markup=reminders_list_keyboard(items))


# ============ Просмотр / удаление ============

@router.callback_query(F.data.startswith("reminder_view:"))
async def view_reminder(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()
    reminder_id = int(callback.data.split(":")[1])

    result = await session.execute(
        select(UserReminder)
        .where(UserReminder.id == reminder_id)
        .where(UserReminder.user_id == user.id)
    )
    r = result.scalar_one_or_none()
    if r is None:
        await callback.message.answer("❌ Напоминание не найдено")
        return

    dt = r.remind_at.strftime("%d.%m.%Y в %H:%M")
    text = (
        f"🔔 <b>{r.title}</b>\n\n"
        f"📅 Когда: <b>{dt}</b>\n"
    )
    if r.text:
        text += f"📝 Заметка: {r.text}\n"
    text += f"\nСтатус: {'✅ отправлено' if r.is_sent else '⏳ ожидает'}"

    await callback.message.answer(
        text, reply_markup=reminder_item_keyboard(r.id)
    )


@router.callback_query(F.data.startswith("reminder_delete:"))
async def delete_reminder(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()
    reminder_id = int(callback.data.split(":")[1])

    result = await session.execute(
        select(UserReminder)
        .where(UserReminder.id == reminder_id)
        .where(UserReminder.user_id == user.id)
    )
    r = result.scalar_one_or_none()
    if r is None:
        await callback.message.answer("❌ Напоминание не найдено")
        return

    await session.delete(r)
    await session.flush()

    await callback.message.answer(
        "🗑 Напоминание удалено.",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data.startswith("reminder_dismiss:"))
async def dismiss_reminder(callback: CallbackQuery):
    """Кнопка «✅ Понятно» в отправленном напоминании."""
    await callback.answer("Хорошо!")
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


# ============ Создание ============

@router.callback_query(F.data == "reminder:add")
async def start_add_reminder(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User
):
    await callback.answer()

    from sqlalchemy import func
    active_count = (await session.execute(
        select(func.count()).select_from(UserReminder)
        .where(UserReminder.user_id == user.id)
        .where(UserReminder.is_sent.is_(False))
    )).scalar_one()

    if active_count >= MAX_ACTIVE_REMINDERS:
        await callback.message.answer(
            f"⚠️ У вас уже {active_count} активных напоминаний — это максимум.\n\n"
            "Удалите что-то из списка, чтобы создать новое.",
            reply_markup=main_menu_keyboard(),
        )
        return

    await state.set_state(UserReminderStates.entering_title)
    await callback.message.answer(
        "➕ <b>Новое напоминание, шаг 1/3.</b>\n\n"
        "О чём напомнить?\n"
        "Пример: <code>ДР Маши</code>, <code>Поздравить маму</code>, "
        "<code>Годовщина с Катей</code>",
        reply_markup=reminder_cancel_keyboard(),
    )


@router.message(UserReminderStates.entering_title)
async def process_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ Заголовок от 1 до 128 символов:")
        return

    await state.update_data(reminder_title=title)
    await state.set_state(UserReminderStates.entering_date)
    await message.answer(
        f"Заголовок: <b>{title}</b>\n\n"
        "<b>Шаг 2/3.</b> Когда напомнить?\n\n"
        "Форматы:\n"
        "• <code>15.12.2026 18:30</code> — точная дата и время\n"
        "• <code>15.12.2026</code> — напомню в 10:00\n"
        "• <code>15.12</code> — ближайшее 15 декабря (в 10:00)\n\n"
        "<i>Дата должна быть в будущем.</i>",
        reply_markup=reminder_cancel_keyboard(),
    )


@router.message(UserReminderStates.entering_date)
async def process_date(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    dt = parse_remind_date(text)

    if dt is None:
        await message.answer(
            "❌ Не понял дату. Попробуйте:\n"
            "• <code>15.12.2026 18:30</code>\n"
            "• <code>15.12.2026</code>\n"
            "• <code>15.12</code>",
            reply_markup=reminder_cancel_keyboard(),
        )
        return

    now = datetime.now(timezone.utc)
    if dt <= now:
        await message.answer(
            "❌ Дата должна быть в будущем. Попробуйте ещё:",
            reply_markup=reminder_cancel_keyboard(),
        )
        return

    # Не дальше 5 лет
    if (dt - now).days > 5 * 365:
        await message.answer(
            "❌ Слишком далеко — напомню максимум за 5 лет. Выберите дату поближе.",
            reply_markup=reminder_cancel_keyboard(),
        )
        return

    await state.update_data(reminder_at=dt.isoformat())
    await state.set_state(UserReminderStates.entering_text)
    dt_str = dt.strftime("%d.%m.%Y в %H:%M")
    await message.answer(
        f"⏰ Напомню: <b>{dt_str}</b>\n\n"
        "<b>Шаг 3/3.</b> Добавить заметку? "
        "(например «купить цветы» — до 300 символов)\n\n"
        "Или пропустите:",
        reply_markup=reminder_skip_text_keyboard(),
    )


@router.callback_query(F.data == "reminder:skip_text")
async def skip_text(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer()
    # Создаём напоминание без текста
    data = await state.get_data()
    remind_at = datetime.fromisoformat(data["reminder_at"])

    r = UserReminder(
        user_id=user.id,
        title=data["reminder_title"],
        text=None,
        remind_at=remind_at,
        is_sent=False,
    )
    session.add(r)
    await session.flush()

    dt_str = remind_at.strftime("%d.%m.%Y в %H:%M")
    await state.clear()
    await callback.message.edit_text(
        f"✅ <b>Напоминание создано!</b>\n\n"
        f"🔔 {r.title}\n"
        f"📅 {dt_str}\n"
        "\nЯ пришлю сообщение точно в это время. Это <b>бесплатно</b>.",
        reply_markup=await _get_menu_kb(),
    )


@router.message(UserReminderStates.entering_text)
async def process_text(
    message: Message, state: FSMContext, session: AsyncSession, user: User
):
    text = (message.text or "").strip()
    if text == "-":
        text = ""
    elif len(text) > 300:
        await message.answer("❌ Заметка до 300 символов. Попробуйте короче:")
        return

    data = await state.get_data()
    remind_at = datetime.fromisoformat(data["reminder_at"])

    r = UserReminder(
        user_id=user.id,
        title=data["reminder_title"],
        text=text or None,
        remind_at=remind_at,
        is_sent=False,
    )
    session.add(r)
    await session.flush()

    dt_str = remind_at.strftime("%d.%m.%Y в %H:%M")
    await state.clear()
    await message.answer(
        f"✅ <b>Напоминание создано!</b>\n\n"
        f"🔔 {r.title}\n"
        f"📅 {dt_str}\n"
        + (f"📝 {r.text}\n" if r.text else "")
        + "\nЯ пришлю сообщение точно в это время. Это <b>бесплатно</b>.",
        reply_markup=await _get_menu_kb(),
    )


