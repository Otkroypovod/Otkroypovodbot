from decimal import Decimal, InvalidOperation

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.admin import (
    admin_cancel_keyboard,
    admin_confirm_delete_keyboard,
    admin_main_keyboard,
    admin_occasions_keyboard,
    admin_promo_actions_keyboard,
    admin_promo_list_keyboard,
    admin_promo_targets_keyboard,
    admin_template_actions_keyboard,
    admin_templates_list_keyboard,
)
from app.bot.states import AdminPromoStates, AdminStates
from app.catalog.occasions import OCCASIONS
from app.config import settings
from app.models import Order, PostcardTemplate, PromoCode, Review, User

router = Router(name="admin")


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


# ============ Вход ============

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, user: User):
    if not is_admin(message.from_user.id):
        await message.answer(
            "⛔️ Команда только для администратора.\n\n"
            f"Ваш ID: <code>{message.from_user.id}</code>\n"
            "Добавьте его в ADMIN_IDS в .env."
        )
        return
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        "🎛 <b>Панель администратора</b>\n\nЧто делаем?",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data == "admin:main")
async def back_to_admin(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.set_state(AdminStates.in_panel)
    await callback.message.edit_text(
        "🎛 <b>Панель администратора</b>\n\nЧто делаем?",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


# ============ Шаблоны ============

@router.callback_query(F.data == "admin:list_templates")
async def list_templates(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    result = await session.execute(
        select(PostcardTemplate).order_by(
            PostcardTemplate.occasion, PostcardTemplate.price
        )
    )
    templates = result.scalars().all()

    if not templates:
        await callback.message.edit_text(
            "📋 <b>Шаблонов пока нет</b>\n\nДобавьте первый!",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    items = [
        {
            "id": t.id,
            "title": t.title,
            "occasion": t.occasion,
            "price": int(t.price),
            "is_active": t.is_active,
        }
        for t in templates
    ]
    await callback.message.edit_text(
        f"📋 <b>Все шаблоны ({len(templates)})</b>\n\n"
        "✅ — активен, ⏸ — скрыт. Нажмите для управления:",
        reply_markup=admin_templates_list_keyboard(items),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:edit_template:"))
async def edit_template(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None:
        await callback.answer("Шаблон не найден", show_alert=True)
        return

    await callback.message.edit_text(
        f"<b>{template.title}</b>\n\n"
        f"<b>Код:</b> <code>{template.code}</code>\n"
        f"<b>Повод:</b> {template.occasion}\n"
        f"<b>Цена:</b> {int(template.price)} ₽\n"
        f"<b>Описание:</b> {template.description}\n"
        f"<b>Статус:</b> {'✅ активен' if template.is_active else '⏸ скрыт'}",
        reply_markup=admin_template_actions_keyboard(
            template.id, template.is_active
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:toggle_template:"))
async def toggle_template(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None:
        await callback.answer("Не найден", show_alert=True)
        return

    template.is_active = not template.is_active
    await session.flush()

    await callback.answer(
        "✅ Активирован" if template.is_active else "⏸ Скрыт"
    )
    await callback.message.edit_text(
        f"<b>{template.title}</b>\n\n"
        f"<b>Код:</b> <code>{template.code}</code>\n"
        f"<b>Повод:</b> {template.occasion}\n"
        f"<b>Цена:</b> {int(template.price)} ₽\n"
        f"<b>Описание:</b> {template.description}\n"
        f"<b>Статус:</b> {'✅ активен' if template.is_active else '⏸ скрыт'}",
        reply_markup=admin_template_actions_keyboard(
            template.id, template.is_active
        ),
    )


@router.callback_query(F.data.startswith("admin:edit_price:"))
async def start_edit_price(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    await state.update_data(editing_template_id=template_id)
    await state.set_state(AdminStates.edit_price)
    await callback.message.edit_text(
        "💰 Введите новую цену в рублях (целое число):",
        reply_markup=admin_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.edit_price)
async def process_edit_price(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    try:
        price = Decimal(message.text.strip())
        if price <= 0 or price > 100000:
            raise InvalidOperation
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("❌ Введите целое число от 1 до 100000.")
        return

    data = await state.get_data()
    template = await session.get(PostcardTemplate, data["editing_template_id"])
    if template is None:
        await state.clear()
        await message.answer("❌ Шаблон не найден")
        return

    template.price = price
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ Цена обновлена: <b>{int(price)} ₽</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:delete_template:"))
async def confirm_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await callback.message.edit_text(
        f"⚠️ Удалить шаблон <b>{template.title}</b>?\n\n"
        "Действие нельзя отменить. Существующие заказы останутся.",
        reply_markup=admin_confirm_delete_keyboard(template_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:confirm_delete:"))
async def do_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await session.delete(template)
    await session.flush()

    await callback.message.edit_text(
        "🗑 Шаблон удалён.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Удалено")


@router.callback_query(F.data == "admin:add_template")
async def start_add_template(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    await callback.message.edit_text(
        "📋 <b>Шаг 1/4.</b> Выберите повод для новой открытки:",
        reply_markup=admin_occasions_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:new_occasion:"))
async def new_template_occasion(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":")[2]
    if occasion not in OCCASIONS:
        await callback.answer("Неизвестный повод", show_alert=True)
        return

    await state.update_data(new_occasion=occasion)
    await state.set_state(AdminStates.new_template_title)
    await callback.message.edit_text(
        f"<b>Шаг 2/4.</b> Повод: {OCCASIONS[occasion]['title']}\n\n"
        "Введите <b>название</b> открытки:",
        reply_markup=admin_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.new_template_title)
async def new_template_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ Название от 1 до 128 символов.")
        return

    await state.update_data(new_title=title)
    await state.set_state(AdminStates.new_template_description)
    await message.answer(
        "<b>Шаг 3/4.</b> Введите <b>описание</b>:",
        reply_markup=admin_cancel_keyboard(),
    )


@router.message(AdminStates.new_template_description)
async def new_template_description(message: Message, state: FSMContext):
    desc = (message.text or "").strip()
    if not desc or len(desc) > 500:
        await message.answer("❌ Описание от 1 до 500 символов.")
        return

    await state.update_data(new_description=desc)
    await state.set_state(AdminStates.new_template_price)
    await message.answer(
        "<b>Шаг 4/4.</b> Введите <b>цену</b> в рублях (целое число):",
        reply_markup=admin_cancel_keyboard(),
    )


@router.message(AdminStates.new_template_price)
async def new_template_price(
    message: Message, state: FSMContext, session: AsyncSession
):
    try:
        price = Decimal(message.text.strip())
        if price <= 0 or price > 100000:
            raise InvalidOperation
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("❌ Введите целое число от 1 до 100000.")
        return

    data = await state.get_data()
    occasion = data["new_occasion"]
    title = data["new_title"]

    count_result = await session.execute(
        select(func.count()).select_from(PostcardTemplate)
    )
    n = count_result.scalar_one() + 1
    code = f"{occasion}_custom_{n}"

    template = PostcardTemplate(
        code=code,
        occasion=occasion,
        title=title,
        description=data["new_description"],
        price=price,
        html_template="interactive.html",
        is_active=True,
    )
    session.add(template)
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ <b>Открытка создана!</b>\n\n"
        f"<b>{title}</b>\n"
        f"Код: <code>{code}</code>\n"
        f"Цена: {int(price)} ₽",
        reply_markup=admin_main_keyboard(),
    )


# ============ Промокоды ============

@router.message(Command("test_reminder"))
async def cmd_test_reminder(message: Message, session: AsyncSession, user: User):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode
    from app.config import settings
    from app.services.reminders import send_abandoned_cart_reminders

    await message.answer("⏳ Запускаю рассылку (принудительно, игнорируя 24 часа)...")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        stats = await send_abandoned_cart_reminders(
            bot, session, force_all=True
        )
        await session.commit()
    finally:
        await bot.session.close()

    await message.answer(
        f"✅ <b>Готово</b>\n\n"
        f"Найдено неоплаченных: <b>{stats['found']}</b>\n"
        f"Отправлено напоминаний: <b>{stats['sent']}</b>\n"
        f"Ошибок: <b>{stats['errors']}</b>"
    )


# ============ Восстановление пароля ============


# ============ Аналитика ============

@router.callback_query(F.data == "admin:stats")
async def show_stats(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import distinct
    from app.models import UserCard, CardResponse

    # ===== Базовые цифры =====
    users_total = (await session.execute(
        select(func.count()).select_from(User)
    )).scalar_one()
    users_with_consent = (await session.execute(
        select(func.count()).select_from(User).where(User.consent_given.is_(True))
    )).scalar_one()
    users_with_orders = (await session.execute(
        select(func.count(distinct(Order.user_id))).select_from(Order)
    )).scalar_one()
    users_with_paid = (await session.execute(
        select(func.count(distinct(Order.user_id))).where(
            Order.status.in_(["paid", "delivered"])
        )
    )).scalar_one()

    orders_total = (await session.execute(
        select(func.count()).select_from(Order)
    )).scalar_one()
    orders_paid = (await session.execute(
        select(func.count()).select_from(Order).where(
            Order.status.in_(["paid", "delivered"])
        )
    )).scalar_one()
    revenue = (await session.execute(
        select(func.coalesce(func.sum(Order.amount), 0)).where(
            Order.status.in_(["paid", "delivered"])
        )
    )).scalar_one()
    revenue = int(revenue or 0)
    avg_check = revenue // orders_paid if orders_paid else 0

    # ===== Отзывы =====
    reviews_avg_result = await session.execute(
        select(func.avg(Review.rating), func.count(Review.id))
        .where(Review.is_published.is_(True))
    )
    reviews_avg, reviews_count = reviews_avg_result.one()
    reviews_avg = float(reviews_avg) if reviews_avg else 0.0
    reviews_count = int(reviews_count or 0)

    # ===== WebApp-открытки =====
    wa_total = (await session.execute(
        select(func.count()).select_from(UserCard)
    )).scalar_one()
    wa_draft = (await session.execute(
        select(func.count()).select_from(UserCard).where(
            UserCard.status == "draft"
        )
    )).scalar_one()
    wa_published = (await session.execute(
        select(func.count()).select_from(UserCard).where(
            UserCard.status.in_(["published", "responded"])
        )
    )).scalar_one()
    wa_responded = (await session.execute(
        select(func.count()).select_from(UserCard).where(
            UserCard.status == "responded"
        )
    )).scalar_one()
    wa_expired = (await session.execute(
        select(func.count()).select_from(UserCard).where(
            UserCard.status == "expired"
        )
    )).scalar_one()
    wa_deleted = (await session.execute(
        select(func.count()).select_from(UserCard).where(
            UserCard.status == "deleted"
        )
    )).scalar_one()

    # Рефералы
    from app.models import Referral
    referrals_total = (await session.execute(
        select(func.count()).select_from(Referral)
    )).scalar_one()
    referrals_postcards = (await session.execute(
        select(func.coalesce(func.sum(Referral.reward_postcards), 0))
    )).scalar_one()

    # Всего ответов (если кто-то отвечал несколько раз)
    responses_total = (await session.execute(
        select(func.count()).select_from(CardResponse)
    )).scalar_one()

    # Среднее кол-во ответов на открытку
    avg_responses = (
        round(responses_total / wa_published, 1) if wa_published else 0
    )

    # ===== Воронка =====
    def pct(a: int, b: int) -> str:
        if b == 0:
            return "—"
        return f"{a * 100 // b}%"

    # Конверсия WebApp
    wa_conversion = pct(wa_published, wa_total) if wa_total else "—"
    wa_response_rate = pct(wa_responded, wa_published) if wa_published else "—"

    text = (
        "<b>📊 Статистика и воронка</b>\n\n"

        "<b>👥 Пользователи</b>\n"
        f"Всего: <b>{users_total}</b> "
        f"(согласие: {users_with_consent})\n"
        f"Создали заказ: {users_with_orders} "
        f"({pct(users_with_orders, users_total)})\n"
        f"Оплатили: {users_with_paid} "
        f"({pct(users_with_paid, users_total)})\n\n"

        "<b>📦 Заказы</b>\n"
        f"Всего: <b>{orders_total}</b> · "
        f"Оплачено: <b>{orders_paid}</b>\n"
        f"Выручка: <b>{revenue} ₽</b> · "
        f"Средний чек: <b>{avg_check} ₽</b>\n\n"

        "<b>🎨 WebApp-открытки</b>\n"
        f"Всего создано: <b>{wa_total}</b>\n"
        f"  ⏸ Черновики: {wa_draft}\n"
        f"  ✅ Опубликовано: {wa_published}\n"
        f"  💌 С ответом: {wa_responded}\n"
        f"  ⌛ Просрочено: {wa_expired}\n"
        f"  🗑 Удалено: {wa_deleted}\n\n"
        f"Конверсия создания → оплата: <b>{wa_conversion}</b>\n"
        f"Доля ответов: <b>{wa_response_rate}</b>\n"
        f"Всего ответов: <b>{responses_total}</b> · "
        f"Среднее на открытку: <b>{avg_responses}</b>\n\n"

        f"⭐ Отзывов: <b>{reviews_count}</b> "
        f"(средний рейтинг: {reviews_avg:.1f})\n\n"

        f"💳 Robokassa: "
        + (
            "🟢 <b>включена</b> (реальные платежи)\n\n"
            if __import__('app.payments.robokassa', fromlist=['is_enabled']).is_enabled()
            else "🟡 <b>не подключена</b> (тестовый режим)\n\n"
        ) +

        f"👥 Рефералов оплатило: <b>{referrals_total}</b> "
        f"(выдано {int(referrals_postcards)} откр.)\n\n"

        "<i>Воронка: зашли → согласие → создали → оплатили. "
        "WebApp: создали → оплатили → получили ответ.</i>"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "admin:top_templates")
async def top_templates(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import desc

    stmt = (
        select(
            PostcardTemplate.title,
            PostcardTemplate.occasion,
            PostcardTemplate.price,
            func.count(Order.id).label("orders_count"),
            func.coalesce(func.sum(Order.amount), 0).label("total_amount"),
        )
        .join(Order, Order.template_id == PostcardTemplate.id, isouter=True)
        .group_by(PostcardTemplate.id)
        .order_by(desc("orders_count"))
        .limit(10)
    )
    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        await callback.message.edit_text(
            "🏆 <b>Топ шаблонов</b>\n\nПока нет данных.",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    text = "🏆 <b>Топ-10 шаблонов</b>\n\n"
    for i, row in enumerate(rows, 1):
        title, occasion, price, cnt, total = row
        text += (
            f"{i}. <b>{title}</b> [{occasion}]\n"
            f"   {int(price)} ₽ · заказов: {cnt} · "
            f"выручка: {int(total or 0)} ₽\n"
        )

    await callback.message.edit_text(
        text, reply_markup=admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "admin:top_promos")
async def top_promos(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import desc

    stmt = (
        select(
            PromoCode.code,
            PromoCode.discount_percent,
            PromoCode.uses,
            PromoCode.max_uses,
            PromoCode.is_active,
            func.count(Order.id).label("applied"),
        )
        .join(Order, Order.promo_code == PromoCode.code, isouter=True)
        .group_by(PromoCode.id)
        .order_by(desc("applied"))
        .limit(10)
    )
    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        await callback.message.edit_text(
            "🎟 <b>Топ промокодов</b>\n\nПромокодов пока нет.",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    text = "🎟 <b>Топ-10 промокодов</b>\n\n"
    for i, row in enumerate(rows, 1):
        code, pct_val, uses, max_uses, active, applied = row
        status = "✅" if active else "⏸"
        limit = f"/{max_uses}" if max_uses else "/∞"
        text += (
            f"{i}. {status} <code>{code}</code> −{pct_val}%\n"
            f"   применён: {applied} раз · счётчик: {uses}{limit}\n"
        )

    await callback.message.edit_text(
        text, reply_markup=admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "admin:revenue")
async def revenue_by_day(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import desc, text as sql_text

    # Простой запрос: сумма выручки по дням за последние 30 дней
    stmt = sql_text("""
        SELECT DATE(created_at) as day,
               COUNT(*) as cnt,
               COALESCE(SUM(amount), 0) as total
        FROM orders
        WHERE status IN ('paid', 'delivered')
          AND created_at >= datetime('now', '-30 days')
        GROUP BY DATE(created_at)
        ORDER BY day DESC
        LIMIT 30
    """)
    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        await callback.message.edit_text(
            "📈 <b>Выручка по дням</b>\n\n"
            "За последние 30 дней оплаченных заказов не было.",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    # Итоги
    total_all = sum(int(r[2]) for r in rows)
    total_orders = sum(int(r[1]) for r in rows)

    text = (
        f"📈 <b>Выручка по дням</b> (30 дней)\n\n"
        f"Всего: <b>{total_all} ₽</b> за {total_orders} заказов\n\n"
    )

    # Простой горизонтальный график
    max_val = max(int(r[2]) for r in rows) if rows else 1
    for day, cnt, total in rows:
        total_int = int(total)
        bar_len = max(1, total_int * 20 // max_val) if max_val else 1
        bar = "█" * bar_len
        text += f"<code>{day[5:]}</code> {bar} {total_int}₽ ({cnt})\n"

    # Если много дней — обрежем
    if len(text) > 3800:
        text = text[:3800] + "\n<i>(...)</i>"

    await callback.message.edit_text(
        text, reply_markup=admin_main_keyboard()
    )
    await callback.answer()


# ============ Промокоды ============

@router.callback_query(F.data == "admin:promo_list")
async def admin_promo_list(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    result = await session.execute(select(PromoCode))
    promos = result.scalars().all()

    items = [
        {
            "id": p.id,
            "code": p.code,
            "discount_percent": p.discount_percent,
            "uses": p.uses,
            "max_uses": p.max_uses,
            "is_active": p.is_active,
            "applicable_template_ids": p.applicable_template_ids,
        }
        for p in promos
    ]
    if promos:
        text = (
            f"🎟 <b>Промокоды ({len(promos)})</b>\n\n"
            "✅ — активен, ⏸ — скрыт, 🎯N — привязан к N шаблонам.\n"
            "Нажмите на промокод для управления."
        )
    else:
        text = "🎟 <b>Промокодов пока нет</b>\n\nСоздайте первый!"

    await callback.message.edit_text(
        text, reply_markup=admin_promo_list_keyboard(items)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:promo_view:"))
async def admin_promo_view(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    # Сколько шаблонов привязано
    if promo.applicable_template_ids:
        target_text = f"🎯 Только на {len(promo.applicable_template_ids)} шаблон(ов)"
    else:
        target_text = "🌐 На все открытки"

    limit = (
        f"до {promo.max_uses}" if promo.max_uses else "безлимит"
    )

    await callback.message.edit_text(
        f"🎟 <b>Промокод <code>{promo.code}</code></b>\n\n"
        f"Скидка: <b>{promo.discount_percent}%</b>\n"
        f"Использований: <b>{promo.uses}</b> (лимит: {limit})\n"
        f"Действует: <b>{target_text}</b>\n"
        f"Статус: {'✅ активен' if promo.is_active else '⏸ выключен'}",
        reply_markup=admin_promo_actions_keyboard(
            promo.id, promo.is_active
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:promo_toggle:"))
async def admin_promo_toggle(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    promo.is_active = not promo.is_active
    await session.flush()
    await callback.answer(
        "✅ Включён" if promo.is_active else "⏸ Выключен"
    )
    await admin_promo_view(callback, session)


@router.callback_query(F.data.startswith("admin:promo_delete:"))
async def admin_promo_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await session.delete(promo)
    await session.flush()
    await callback.message.edit_text(
        "🗑 Промокод удалён.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Удалено")


@router.callback_query(F.data == "admin:promo_add")
async def admin_promo_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    await state.set_state(AdminPromoStates.code)
    await callback.message.edit_text(
        "🎟 <b>Создание промокода, шаг 1/4.</b>\n\n"
        "Введите код (латиница и цифры, до 64 символов):\n"
        "Пример: <code>LOVE10</code>",
        reply_markup=admin_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminPromoStates.code)
async def admin_promo_code(
    message: Message, state: FSMContext, session: AsyncSession
):
    code = (message.text or "").strip().upper()
    if (
        not code
        or len(code) > 64
        or not code.replace("-", "").replace("_", "").isalnum()
    ):
        await message.answer(
            "❌ Код — до 64 символов, только латиница, цифры, `_`, `-`. Попробуйте ещё:"
        )
        return

    exists = (
        await session.execute(
            select(PromoCode).where(PromoCode.code == code)
        )
    ).scalar_one_or_none()
    if exists:
        await message.answer("❌ Такой код уже существует. Введите другой:")
        return

    await state.update_data(promo_code=code)
    await state.set_state(AdminPromoStates.discount)
    await message.answer(
        f"Код: <code>{code}</code>\n\n"
        "<b>Шаг 2/4.</b> Скидка в процентах (1-100):"
    )


@router.message(AdminPromoStates.discount)
async def admin_promo_discount(message: Message, state: FSMContext):
    try:
        discount = int((message.text or "").strip())
        if not (1 <= discount <= 100):
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите число от 1 до 100 (100 = бесплатно):")
        return

    await state.update_data(promo_discount=discount)
    await state.set_state(AdminPromoStates.max_uses)
    hint = (
        " ⚠️ <i>100% — открытки по этому коду будут бесплатными</i>"
        if discount == 100 else ""
    )
    await message.answer(
        f"Скидка: <b>{discount}%</b>{hint}\n\n"
        "<b>Шаг 3/4.</b> Максимум использований (или «∞» для безлимита):"
    )


@router.message(AdminPromoStates.max_uses)
async def admin_promo_max_uses(
    message: Message, state: FSMContext, session: AsyncSession
):
    raw = (message.text or "").strip()
    max_uses = None
    if raw not in ("∞", "inf", "infinity", ""):
        try:
            max_uses = int(raw)
            if max_uses < 1:
                raise ValueError
        except ValueError:
            await message.answer("❌ Введите целое число ≥1 или «∞» для безлимита:")
            return

    await state.update_data(promo_max_uses=max_uses)
    await state.set_state(AdminPromoStates.select_templates)
    await state.update_data(_selected_template_ids=[])

    # Показываем список шаблонов
    result = await session.execute(
        select(PostcardTemplate)
        .where(PostcardTemplate.is_active.is_(True))
        .order_by(PostcardTemplate.occasion, PostcardTemplate.price)
    )
    templates = result.scalars().all()
    items = [
        {
            "id": t.id, "title": t.title,
            "occasion": t.occasion, "price": int(t.price),
        }
        for t in templates
    ]

    await message.answer(
        "<b>Шаг 4/4.</b> К каким открыткам применить промокод?\n\n"
        "• <b>🌐 Все открытки</b> — без привязки (по умолчанию)\n"
        "• Или отметьте <b>конкретные</b> шаблоны ✅ и нажмите «Готово»",
        reply_markup=admin_promo_targets_keyboard(items, []),
    )


# ============ Мультивыбор шаблонов для промокода ============

async def _refresh_targets_keyboard(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    data = await state.get_data()
    selected = data.get("_selected_template_ids", [])

    result = await session.execute(
        select(PostcardTemplate)
        .where(PostcardTemplate.is_active.is_(True))
        .order_by(PostcardTemplate.occasion, PostcardTemplate.price)
    )
    templates = result.scalars().all()
    items = [
        {
            "id": t.id, "title": t.title,
            "occasion": t.occasion, "price": int(t.price),
        }
        for t in templates
    ]
    await callback.message.edit_reply_markup(
        reply_markup=admin_promo_targets_keyboard(items, selected)
    )


@router.callback_query(F.data == "admin:promo_target_all")
async def promo_target_all(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.update_data(_selected_template_ids=[])
    await _refresh_targets_keyboard(callback, state, session)
    await callback.answer("Все открытки")


@router.callback_query(F.data.startswith("admin:promo_target_toggle:"))
async def promo_target_toggle(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[2])
    data = await state.get_data()
    selected = set(data.get("_selected_template_ids", []))
    if tid in selected:
        selected.discard(tid)
    else:
        selected.add(tid)
    await state.update_data(_selected_template_ids=sorted(selected))
    await _refresh_targets_keyboard(callback, state, session)
    await callback.answer()


@router.callback_query(F.data == "admin:promo_target_done")
async def promo_target_done(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    data = await state.get_data()
    selected = data.get("_selected_template_ids", [])

    promo = PromoCode(
        code=data["promo_code"],
        discount_percent=data["promo_discount"],
        max_uses=data.get("promo_max_uses"),
        uses=0,
        is_active=True,
        applicable_template_ids=selected if selected else None,
    )
    session.add(promo)
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    target = (
        f"🎯 На {len(selected)} шаблон(ов)"
        if selected else "🌐 На все открытки"
    )
    limit = (
        f"до {promo.max_uses}" if promo.max_uses else "безлимит"
    )
    await callback.message.edit_text(
        f"✅ <b>Промокод создан!</b>\n\n"
        f"Код: <code>{promo.code}</code>\n"
        f"Скидка: {promo.discount_percent}%\n"
        f"Лимит: {limit}\n"
        f"Привязка: {target}",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Готово")


@router.callback_query(F.data == "admin:promo_target_cancel")
async def promo_target_cancel(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.set_state(AdminStates.in_panel)
    await callback.message.edit_text(
        "❌ Создание промокода отменено.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


# ============ Изменение привязки существующего промокода ============

@router.callback_query(F.data.startswith("admin:promo_edit_targets:"))
async def promo_edit_targets(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(
        _edit_promo_id=promo_id,
        _selected_template_ids=promo.applicable_template_ids or [],
    )
    await state.set_state(AdminPromoStates.select_templates)

    result = await session.execute(
        select(PostcardTemplate)
        .where(PostcardTemplate.is_active.is_(True))
        .order_by(PostcardTemplate.occasion, PostcardTemplate.price)
    )
    templates = result.scalars().all()
    items = [
        {
            "id": t.id, "title": t.title,
            "occasion": t.occasion, "price": int(t.price),
        }
        for t in templates
    ]

    await callback.message.edit_text(
        f"🎯 <b>Привязка промокода <code>{promo.code}</code></b>\n\n"
        "Отметьте конкретные шаблоны или «🌐 Все открытки»:",
        reply_markup=admin_promo_targets_keyboard(
            items, promo.applicable_template_ids or []
        ),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:promo_target_done")
async def promo_target_done_existing(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Этот обработчик перехватывает done, если редактируем существующий."""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    data = await state.get_data()
    edit_id = data.get("_edit_promo_id")

    if edit_id:
        # Редактирование существующего
        promo = await session.get(PromoCode, edit_id)
        if promo is None:
            await callback.answer("Не найден", show_alert=True)
            return
        selected = data.get("_selected_template_ids", [])
        promo.applicable_template_ids = selected if selected else None
        await session.flush()
        await state.update_data(_edit_promo_id=None, _selected_template_ids=[])
        await state.set_state(AdminStates.in_panel)

        target = (
            f"🎯 На {len(selected)} шаблон(ов)"
            if selected else "🌐 На все открытки"
        )
        await callback.message.edit_text(
            f"✅ Привязка обновлена: {target}",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer("Обновлено")
    else:
        # Делегируем в создание — вызвать первый обработчик
        await callback.answer("Ошибка: используйте создание")


# ============ Промокоды: категории и даты ============

from app.catalog.occasions import OCCASIONS


@router.callback_query(F.data.startswith("admin:promo_edit_occasions:"))
async def admin_promo_edit_occasions(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(
        _edit_promo_id=promo_id,
        _selected_occasions=promo.applicable_occasions or [],
    )

    occasions_list = [
        (code, meta["title"]) for code, meta in OCCASIONS.items()
    ]
    from app.bot.keyboards.admin import admin_promo_occasions_keyboard
    await callback.message.edit_text(
        f"📁 <b>Категории для <code>{promo.code}</code></b>\n\n"
        "Отметьте категории или «🌐 Все категории»:",
        reply_markup=admin_promo_occasions_keyboard(
            occasions_list, promo.applicable_occasions or []
        ),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:promo_occasion_all")
async def admin_promo_occasion_all(
    callback: CallbackQuery, state: FSMContext
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.update_data(_selected_occasions=[])
    await _refresh_occasions_kb(callback, state)
    await callback.answer("Все категории")


@router.callback_query(F.data.startswith("admin:promo_occasion_toggle:"))
async def admin_promo_occasion_toggle(
    callback: CallbackQuery, state: FSMContext
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    code = callback.data.split(":", 1)[1]
    data = await state.get_data()
    selected = set(data.get("_selected_occasions", []))
    if code in selected:
        selected.discard(code)
    else:
        selected.add(code)
    await state.update_data(_selected_occasions=sorted(selected))
    await _refresh_occasions_kb(callback, state)
    await callback.answer()


async def _refresh_occasions_kb(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get("_selected_occasions", [])
    occasions_list = [
        (code, meta["title"]) for code, meta in OCCASIONS.items()
    ]
    from app.bot.keyboards.admin import admin_promo_occasions_keyboard
    await callback.message.edit_reply_markup(
        reply_markup=admin_promo_occasions_keyboard(
            occasions_list, selected
        )
    )


@router.callback_query(F.data == "admin:promo_occasion_done")
async def admin_promo_occasion_done(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    data = await state.get_data()
    edit_id = data.get("_edit_promo_id")
    selected = data.get("_selected_occasions", [])

    if edit_id:
        promo = await session.get(PromoCode, edit_id)
        if promo is None:
            await callback.answer("Не найден", show_alert=True)
            return
        promo.applicable_occasions = selected if selected else None
        await session.flush()

    await state.update_data(_edit_promo_id=None, _selected_occasions=[])
    target = (
        f"🎯 {len(selected)} категорий" if selected else "🌐 Все категории"
    )
    await callback.message.edit_text(
        f"✅ Категории обновлены: {target}",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Готово")


@router.callback_query(F.data.startswith("admin:promo_edit_dates:"))
async def admin_promo_edit_dates(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    promo_id = int(callback.data.split(":")[2])
    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(_edit_promo_id=promo_id)
    await state.set_state(AdminPromoStates.edit_dates)

    current_from = (
        promo.valid_from.strftime("%d.%m.%Y %H:%M")
        if promo.valid_from else "не задана"
    )
    current_until = (
        promo.valid_until.strftime("%d.%m.%Y %H:%M")
        if promo.valid_until else "не задана"
    )
    await callback.message.edit_text(
        f"📅 <b>Даты для <code>{promo.code}</code></b>\n\n"
        f"Начало: <b>{current_from}</b>\n"
        f"Конец: <b>{current_until}</b>\n\n"
        "Введите в формате:\n"
        "<code>ДД.ММ.ГГГГ ЧЧ:ММ - ДД.ММ.ГГГГ ЧЧ:ММ</code>\n\n"
        "Или <code>-</code> чтобы убрать обе даты.\n"
        "Или <code>ДД.ММ.ГГГГ</code> — только начало (без конца):\n"
        "<code>01.01.2027 00:00</code>",
        reply_markup=admin_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminPromoStates.edit_dates)
async def admin_promo_save_dates(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    text = (message.text or "").strip()
    data = await state.get_data()
    promo_id = data.get("_edit_promo_id")

    if text == "-":
        valid_from, valid_until = None, None
    else:
        from datetime import datetime
        try:
            parts = [p.strip() for p in text.split(" - ")]
            if len(parts) == 1:
                # только начало
                valid_from = datetime.strptime(parts[0], "%d.%m.%Y %H:%M")
                valid_until = None
            elif len(parts) == 2:
                valid_from = (
                    datetime.strptime(parts[0], "%d.%m.%Y %H:%M")
                    if parts[0] else None
                )
                valid_until = (
                    datetime.strptime(parts[1], "%d.%m.%Y %H:%M")
                    if parts[1] else None
                )
            else:
                raise ValueError
        except ValueError:
            await message.answer(
                "❌ Не понял формат. Пример:\n"
                "<code>01.01.2027 00:00 - 31.01.2027 23:59</code>\n"
                "или <code>-</code> чтобы убрать даты."
            )
            return

    # Конвертируем в UTC (в БД храним UTC)
    from datetime import timezone
    if valid_from:
        valid_from = valid_from.replace(tzinfo=timezone.utc)
    if valid_until:
        valid_until = valid_until.replace(tzinfo=timezone.utc)

    promo = await session.get(PromoCode, promo_id)
    if promo is None:
        await message.answer("❌ Промокод не найден")
        await state.set_state(AdminStates.in_panel)
        return

    promo.valid_from = valid_from
    promo.valid_until = valid_until
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    from_label = (
        valid_from.strftime("%d.%m.%Y %H:%M") if valid_from else "не задана"
    )
    until_label = (
        valid_until.strftime("%d.%m.%Y %H:%M") if valid_until else "не задана"
    )
    await message.answer(
        f"✅ Даты обновлены.\n"
        f"Начало: <b>{from_label}</b>\n"
        f"Конец: <b>{until_label}</b>",
        reply_markup=admin_main_keyboard(),
    )


# ============ Конструктор абонементов ============

from app.bot.keyboards.admin import (
    admin_pack_actions_keyboard,
    admin_pack_cancel_keyboard,
    admin_packs_list_keyboard,
)
from app.bot.states import AdminPackStates
from app.models import SubscriptionPack


@router.callback_query(F.data == "admin:packs_list")
async def admin_packs_list(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    from sqlalchemy import select as _sel
    result = await session.execute(
        _sel(SubscriptionPack).order_by(
            SubscriptionPack.sort_order, SubscriptionPack.count
        )
    )
    packs = result.scalars().all()
    items = [
        {
            "id": p.id, "code": p.code, "title": p.title,
            "emoji": p.emoji, "count": p.count,
            "amount": int(p.amount), "is_active": p.is_active,
        }
        for p in packs
    ]
    text = (
        f"💳 <b>Пакеты абонемента ({len(packs)})</b>\n\n"
        "✅ — активен, ⏸ — скрыт.\n"
        "Нажмите на пакет для управления."
        if packs else
        "💳 <b>Пакетов пока нет</b>\n\nСоздайте первый!"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_packs_list_keyboard(items)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:pack_view:"))
async def admin_pack_view(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    pack = await session.get(SubscriptionPack, pack_id)
    if pack is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await callback.message.edit_text(
        f"{pack.emoji} <b>{pack.title}</b>\n\n"
        f"Код: <code>{pack.code}</code>\n"
        f"Открыток: <b>{pack.count}</b>\n"
        f"Цена: <b>{int(pack.amount)} ₽</b>\n"
        f"Описание: {pack.description or '—'}\n"
        f"Статус: {'✅ активен' if pack.is_active else '⏸ скрыт'}",
        reply_markup=admin_pack_actions_keyboard(pack.id, pack.is_active),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:pack_toggle:"))
async def admin_pack_toggle(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    pack = await session.get(SubscriptionPack, pack_id)
    if pack is None:
        await callback.answer("Не найден", show_alert=True)
        return
    pack.is_active = not pack.is_active
    await session.flush()
    await callback.answer(
        "✅ Активен" if pack.is_active else "⏸ Скрыт"
    )
    await admin_pack_view(callback, session)


@router.callback_query(F.data.startswith("admin:pack_delete:"))
async def admin_pack_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    pack = await session.get(SubscriptionPack, pack_id)
    if pack is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await session.delete(pack)
    await session.flush()
    await callback.message.edit_text(
        "🗑 Пакет удалён.", reply_markup=admin_main_keyboard()
    )
    await callback.answer("Удалено")


@router.callback_query(F.data.startswith("admin:pack_edit_amount:"))
async def admin_pack_edit_amount(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    await state.update_data(_edit_pack_id=pack_id)
    await state.set_state(AdminPackStates.edit_pack_amount)
    await callback.message.edit_text(
        "💰 Введите новую цену (₽, целое число):",
        reply_markup=admin_pack_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminPackStates.edit_pack_amount)
async def admin_pack_save_amount(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    try:
        amount = Decimal(message.text.strip())
        if amount <= 0 or amount > 1000000:
            raise ValueError
    except (ValueError, Exception):
        await message.answer("❌ Введите целое число от 1 до 1000000")
        return

    data = await state.get_data()
    pack = await session.get(SubscriptionPack, data["_edit_pack_id"])
    if pack is None:
        await state.set_state(AdminPackStates.in_packs)
        await message.answer("❌ Пакет не найден")
        return
    pack.amount = amount
    await session.flush()
    await state.set_state(AdminPackStates.in_packs)
    await message.answer(
        f"✅ Цена обновлена: <b>{int(amount)} ₽</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:pack_edit_count:"))
async def admin_pack_edit_count(
    callback: CallbackQuery, state: FSMContext
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    await state.update_data(_edit_pack_id=pack_id)
    await state.set_state(AdminPackStates.edit_pack_count)
    await callback.message.edit_text(
        "📦 Введите новое количество открыток (целое число):",
        reply_markup=admin_pack_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminPackStates.edit_pack_count)
async def admin_pack_save_count(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    try:
        cnt = int(message.text.strip())
        if cnt <= 0 or cnt > 1000:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите целое число от 1 до 1000")
        return

    data = await state.get_data()
    pack = await session.get(SubscriptionPack, data["_edit_pack_id"])
    if pack is None:
        await state.set_state(AdminPackStates.in_packs)
        await message.answer("❌ Пакет не найден")
        return
    pack.count = cnt
    await session.flush()
    await state.set_state(AdminPackStates.in_packs)
    await message.answer(
        f"✅ Количество обновлено: <b>{cnt} шт.</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data == "admin:pack_add")
async def admin_pack_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.set_state(AdminPackStates.new_pack_code)
    await callback.message.edit_text(
        "➕ <b>Новый пакет, шаг 1/6.</b>\n\n"
        "Введите код (латиница, без пробелов):\n"
        "Пример: <code>vip10</code> или <code>summer3</code>",
        reply_markup=admin_pack_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminPackStates.new_pack_code)
async def admin_pack_new_code(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    code = (message.text or "").strip().lower()
    if not code or len(code) > 32 or not code.replace("_", "").replace("-", "").isalnum():
        await message.answer(
            "❌ Код: до 32 символов, латиница, цифры, `_`, `-`"
        )
        return
    exists = (await session.execute(
        select(SubscriptionPack).where(SubscriptionPack.code == code)
    )).scalar_one_or_none()
    if exists:
        await message.answer("❌ Такой код уже есть. Введите другой:")
        return
    await state.update_data(pack_code=code)
    await state.set_state(AdminPackStates.new_pack_title)
    await message.answer(
        f"Код: <code>{code}</code>\n\n"
        "<b>Шаг 2/6.</b> Введите название (например «VIP-пакет»):"
    )


@router.message(AdminPackStates.new_pack_title)
async def admin_pack_new_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 64:
        await message.answer("❌ Название от 1 до 64 символов")
        return
    await state.update_data(pack_title=title)
    await state.set_state(AdminPackStates.new_pack_emoji)
    await message.answer(
        f"Название: <b>{title}</b>\n\n"
        "<b>Шаг 3/6.</b> Отправьте эмодзи для пакета (один символ):\n"
        "Пример: 🎁 🎉 🔥 💎 🎯"
    )


@router.message(AdminPackStates.new_pack_emoji)
async def admin_pack_new_emoji(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    emoji = (message.text or "").strip()
    if not emoji or len(emoji) > 8:
        await message.answer("❌ Отправьте один эмодзи")
        return
    await state.update_data(pack_emoji=emoji)
    await state.set_state(AdminPackStates.new_pack_count)
    await message.answer(
        f"Эмодзи: {emoji}\n\n"
        "<b>Шаг 4/6.</b> Количество открыток (целое число):"
    )


@router.message(AdminPackStates.new_pack_count)
async def admin_pack_new_count(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        cnt = int(message.text.strip())
        if cnt <= 0 or cnt > 1000:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите целое число от 1 до 1000")
        return
    await state.update_data(pack_count=cnt)
    await state.set_state(AdminPackStates.new_pack_amount)
    await message.answer(
        f"Количество: <b>{cnt} шт.</b>\n\n"
        "<b>Шаг 5/6.</b> Цена в рублях (целое число):"
    )


@router.message(AdminPackStates.new_pack_amount)
async def admin_pack_new_amount(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        amount = Decimal(message.text.strip())
        if amount <= 0 or amount > 1000000:
            raise ValueError
    except (ValueError, Exception):
        await message.answer("❌ Введите целое число от 1 до 1000000")
        return
    await state.update_data(pack_amount=str(amount))
    await state.set_state(AdminPackStates.new_pack_description)
    await message.answer(
        f"Цена: <b>{int(amount)} ₽</b>\n\n"
        "<b>Шаг 6/6.</b> Описание (необязательно, до 255 символов).\n"
        "Или отправьте <code>-</code>, чтобы пропустить."
    )


@router.message(AdminPackStates.new_pack_description)
async def admin_pack_new_description(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    description = "" if text == "-" else text
    if len(description) > 255:
        await message.answer("❌ До 255 символов")
        return

    data = await state.get_data()

    # Определяем sort_order — в конец
    from sqlalchemy import func as _func
    max_order = (await session.execute(
        select(_func.coalesce(_func.max(SubscriptionPack.sort_order), 0))
    )).scalar_one()
    next_order = (max_order or 0) + 1

    pack = SubscriptionPack(
        code=data["pack_code"],
        title=data["pack_title"],
        emoji=data["pack_emoji"],
        count=data["pack_count"],
        amount=Decimal(data["pack_amount"]),
        description=description,
        sort_order=next_order,
        is_active=True,
    )
    session.add(pack)
    await session.flush()

    await state.set_state(AdminPackStates.in_packs)
    await message.answer(
        f"✅ <b>Пакет создан!</b>\n\n"
        f"{pack.emoji} <b>{pack.title}</b>\n"
        f"Код: <code>{pack.code}</code>\n"
        f"{pack.count} шт. · {int(pack.amount)} ₽",
        reply_markup=admin_main_keyboard(),
    )


@router.message(Command("test_user_reminders"))
async def cmd_test_user_reminders(
    message: Message, session: AsyncSession, user: User
):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode
    from app.config import settings
    from app.services.reminders import send_user_reminders

    await message.answer("⏳ Проверяю напоминания (принудительно)...")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        stats = await send_user_reminders(bot, session)
        await session.commit()
    finally:
        await bot.session.close()

    await message.answer(
        f"✅ <b>Готово</b>\n\n"
        f"Найдено: <b>{stats['found']}</b>\n"
        f"Отправлено: <b>{stats['sent']}</b>\n"
        f"Ошибок: <b>{stats['errors']}</b>"
    )


# ============ Категории меню ============

from app.bot.keyboards.admin import (
    admin_section_actions_keyboard,
    admin_section_cancel_keyboard,
    admin_sections_list_keyboard,
)
from app.bot.states import AdminSectionStates
from app.models import MenuSection


@router.callback_query(F.data == "admin:sections_list")
async def admin_sections_list(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import select as _sel
    result = await session.execute(
        _sel(MenuSection).order_by(
            MenuSection.sort_order, MenuSection.id
        )
    )
    sections = result.scalars().all()
    items = [
        {
            "id": s.id, "code": s.code, "title": s.title,
            "is_active": s.is_active,
        }
        for s in sections
    ]
    text = (
        f"📁 <b>Категории меню ({len(sections)})</b>\n\n"
        "✅ — активна, ⏸ — скрыта.\n"
        "Нажмите на категорию для управления."
        if sections else
        "📁 <b>Категорий пока нет</b>\n\nДобавьте первую!"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_sections_list_keyboard(items)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:section_view:"))
async def admin_section_view(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return

    await callback.message.edit_text(
        f"📁 <b>{s.title}</b>\n\n"
        f"Код: <code>{s.code}</code>\n"
        f"Эмодзи: {s.emoji}\n"
        f"Описание: {s.description or '—'}\n"
        f"Порядок: {s.sort_order}\n"
        f"Статус: {'✅ активна' if s.is_active else '⏸ скрыта'}",
        reply_markup=admin_section_actions_keyboard(s.id, s.is_active),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:section_toggle:"))
async def admin_section_toggle(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return
    s.is_active = not s.is_active
    await session.flush()
    await callback.answer("✅ Активна" if s.is_active else "⏸ Скрыта")
    await admin_section_view(callback, session)


@router.callback_query(F.data.startswith("admin:section_up:"))
async def admin_section_up(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return
    s.sort_order = max(0, s.sort_order - 1)
    await session.flush()
    await callback.answer("⬆️")
    await admin_section_view(callback, session)


@router.callback_query(F.data.startswith("admin:section_down:"))
async def admin_section_down(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return
    s.sort_order = s.sort_order + 1
    await session.flush()
    await callback.answer("⬇️")
    await admin_section_view(callback, session)


@router.callback_query(F.data.startswith("admin:section_delete:"))
async def admin_section_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return
    # Проверяем, есть ли шаблоны
    from sqlalchemy import select as _sel, func as _f
    cnt = (await session.execute(
        _sel(_f.count()).select_from(PostcardTemplate)
        .where(PostcardTemplate.occasion == s.code)
    )).scalar_one()
    if cnt > 0:
        await callback.answer(
            f"⚠️ В категории {cnt} шаблон(ов). Сначала скройте/удалите их.",
            show_alert=True,
        )
        return
    await session.delete(s)
    await session.flush()
    await callback.message.edit_text(
        "🗑 Категория удалена.", reply_markup=admin_main_keyboard()
    )
    await callback.answer("Удалено")


# ============ Редактирование полей ============

@router.callback_query(F.data.startswith("admin:section_edit_title:"))
async def admin_section_edit_title(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    await state.update_data(_edit_section_id=sec_id)
    await state.set_state(AdminSectionStates.edit_title)
    await callback.message.edit_text(
        "✏️ Введите новое название (например «🎂 День рождения»):",
        reply_markup=admin_section_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminSectionStates.edit_title)
async def admin_section_save_title(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 64:
        await message.answer("❌ Название от 1 до 64 символов")
        return
    data = await state.get_data()
    s = await session.get(MenuSection, data["_edit_section_id"])
    if s is None:
        await message.answer("❌ Не найдена")
        await state.set_state(AdminSectionStates.in_sections)
        return
    s.title = title
    await session.flush()
    await state.set_state(AdminSectionStates.in_sections)
    await message.answer(
        f"✅ Название обновлено: <b>{title}</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:section_edit_emoji:"))
async def admin_section_edit_emoji(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    await state.update_data(_edit_section_id=sec_id)
    await state.set_state(AdminSectionStates.edit_emoji)
    await callback.message.edit_text(
        "🎨 Отправьте новый эмодзи (один символ):",
        reply_markup=admin_section_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminSectionStates.edit_emoji)
async def admin_section_save_emoji(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    emoji = (message.text or "").strip()
    if not emoji or len(emoji) > 8:
        await message.answer("❌ Отправьте один эмодзи")
        return
    data = await state.get_data()
    s = await session.get(MenuSection, data["_edit_section_id"])
    if s is None:
        await message.answer("❌ Не найдена")
        await state.set_state(AdminSectionStates.in_sections)
        return
    s.emoji = emoji
    await session.flush()
    await state.set_state(AdminSectionStates.in_sections)
    await message.answer(
        f"✅ Эмодзи обновлён: {emoji}",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:section_edit_desc:"))
async def admin_section_edit_desc(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    sec_id = int(callback.data.split(":")[2])
    await state.update_data(_edit_section_id=sec_id)
    await state.set_state(AdminSectionStates.edit_description)
    await callback.message.edit_text(
        "📝 Введите описание (до 255 символов) или <code>-</code> чтобы очистить:",
        reply_markup=admin_section_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminSectionStates.edit_description)
async def admin_section_save_desc(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    desc = "" if text == "-" else text
    if len(desc) > 255:
        await message.answer("❌ До 255 символов")
        return
    data = await state.get_data()
    s = await session.get(MenuSection, data["_edit_section_id"])
    if s is None:
        await message.answer("❌ Не найдена")
        await state.set_state(AdminSectionStates.in_sections)
        return
    s.description = desc
    await session.flush()
    await state.set_state(AdminSectionStates.in_sections)
    await message.answer(
        "✅ Описание обновлено",
        reply_markup=admin_main_keyboard(),
    )


# ============ Создание новой категории ============

@router.callback_query(F.data == "admin:section_add")
async def admin_section_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await state.set_state(AdminSectionStates.new_code)
    await callback.message.edit_text(
        "➕ <b>Новая категория, шаг 1/4.</b>\n\n"
        "Введите код (латиница, цифры, `_`, без пробелов):\n"
        "Пример: <code>wedding</code>, <code>graduation</code>",
        reply_markup=admin_section_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminSectionStates.new_code)
async def admin_section_new_code(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    code = (message.text or "").strip().lower()
    if not code or len(code) > 64 or not code.replace("_", "").replace("-", "").isalnum():
        await message.answer(
            "❌ Код: до 64 символов, латиница, цифры, `_`, `-`"
        )
        return
    exists = (await session.execute(
        select(MenuSection).where(MenuSection.code == code)
    )).scalar_one_or_none()
    if exists:
        await message.answer("❌ Такой код уже есть. Введите другой:")
        return
    await state.update_data(section_code=code)
    await state.set_state(AdminSectionStates.new_title)
    await message.answer(
        f"Код: <code>{code}</code>\n\n"
        "<b>Шаг 2/4.</b> Введите название (с эмодзи):\n"
        "Пример: <code>💒 Свадьба</code>"
    )


@router.message(AdminSectionStates.new_title)
async def admin_section_new_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 64:
        await message.answer("❌ Название от 1 до 64 символов")
        return
    await state.update_data(section_title=title)
    await state.set_state(AdminSectionStates.new_emoji)
    await message.answer(
        f"Название: <b>{title}</b>\n\n"
        "<b>Шаг 3/4.</b> Отправьте эмодзи (один символ):"
    )


@router.message(AdminSectionStates.new_emoji)
async def admin_section_new_emoji(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    emoji = (message.text or "").strip()
    if not emoji or len(emoji) > 8:
        await message.answer("❌ Один эмодзи")
        return
    await state.update_data(section_emoji=emoji)
    await state.set_state(AdminSectionStates.new_description)
    await message.answer(
        f"Эмодзи: {emoji}\n\n"
        "<b>Шаг 4/4.</b> Описание (до 255 символов) или <code>-</code>:"
    )


@router.message(AdminSectionStates.new_description)
async def admin_section_new_description(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    desc = "" if text == "-" else text
    if len(desc) > 255:
        await message.answer("❌ До 255 символов")
        return

    data = await state.get_data()

    # sort_order — в конец
    from sqlalchemy import func as _f
    max_order = (await session.execute(
        select(_f.coalesce(_f.max(MenuSection.sort_order), 0))
    )).scalar_one()

    section = MenuSection(
        code=data["section_code"],
        title=data["section_title"],
        emoji=data["section_emoji"],
        description=desc,
        sort_order=(max_order or 0) + 1,
        is_active=True,
    )
    session.add(section)
    await session.flush()

    await state.set_state(AdminSectionStates.in_sections)
    await message.answer(
        f"✅ <b>Категория создана!</b>\n\n"
        f"{section.title}\n"
        f"Код: <code>{section.code}</code>\n\n"
        "Она сразу появится в главном меню.\n"
        "Теперь добавьте в неё шаблоны через «📋 Список открыток» → «➕ Добавить».",
        reply_markup=admin_main_keyboard(),
    )


# ============ Цвета и оформление категории ============

@router.callback_query(F.data.startswith("admin:section_edit_meta:"))
async def edit_section_meta(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    import json as _json
    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return

    await state.update_data(_edit_section_id=sec_id)
    await state.set_state(AdminSectionStates.upload_section_meta)

    preview = "— пусто —"
    if s.meta_json:
        try:
            txt = _json.dumps(s.meta_json, ensure_ascii=False, indent=2)
            preview = txt[:500] + ("…" if len(txt) > 500 else "")
        except Exception:
            preview = "— ошибка —"

    await callback.message.edit_text(
        f"🌈 <b>Цвета для «{s.title}»</b>\n\n"
        f"Текущие:\n<pre>{preview}</pre>\n\n"
        "Загрузите <code>.json</code> файл. Формат:\n"
        "<pre>{\n"
        '  "color": "#FF5E8A",\n'
        '  "color_dark": "#C7365F",\n'
        '  "emoji": "❤️",\n'
        '  "title": "С днём всех влюблённых"\n'
        "}</pre>\n"
        "Все поля опциональны. Или <code>-</code> чтобы очистить.",
        reply_markup=admin_section_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminSectionStates.upload_section_meta)
async def receive_section_meta(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    # Случай: очистка через "-"
    if message.document is None:
        text = (message.text or "").strip()
        if text == "-":
            data = await state.get_data()
            s = await session.get(MenuSection, data.get("_edit_section_id"))
            if s:
                s.meta_json = None
                await session.flush()
            await state.set_state(AdminSectionStates.in_sections)
            await message.answer(
                "🗑 Оформление очищено.",
                reply_markup=admin_main_keyboard(),
            )
            return
        await message.answer("❌ Отправьте .json файл или «-» для очистки")
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".json"):
        await message.answer("❌ Нужен .json файл")
        return
    if doc.file_size and doc.file_size > 1024 * 1024:
        await message.answer("❌ Файл больше 1 МБ")
        return

    import json as _json
    try:
        bf = await message.bot.get_file(doc.file_id)
        fb = await message.bot.download_file(bf.file_path)
        meta = _json.loads(fb.read().decode("utf-8"))
    except _json.JSONDecodeError as e:
        await message.answer(f"❌ Невалидный JSON: {e}")
        return
    except Exception as e:
        await message.answer("❌ Не удалось прочитать файл")
        return

    if not isinstance(meta, dict):
        await message.answer("❌ JSON должен быть объектом")
        return

    # Валидация полей
    allowed = {"color", "color_dark", "emoji", "title"}
    unknown = set(meta.keys()) - allowed
    if unknown:
        await message.answer(
            f"⚠️ Неизвестные поля: {', '.join(unknown)}\n"
            f"Разрешены: {', '.join(allowed)}"
        )
        return

    data = await state.get_data()
    s = await session.get(MenuSection, data.get("_edit_section_id"))
    if s is None:
        await message.answer("❌ Категория не найдена")
        await state.set_state(AdminSectionStates.in_sections)
        return

    s.meta_json = meta
    await session.flush()
    await state.set_state(AdminSectionStates.in_sections)
    await message.answer(
        f"✅ <b>Оформление обновлено!</b>\n\n"
        f"Цвет: {meta.get('color', '—')}\n"
        f"Эмодзи: {meta.get('emoji', '—')}\n"
        f"Заголовок: {meta.get('title', '—')}",
        reply_markup=admin_main_keyboard(),
    )


# ============ Тест очистки ============

@router.message(Command("test_cleanup"))
async def cmd_test_cleanup(message: Message, session: AsyncSession, user: User):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode
    from app.config import settings
    from app.services.card_cleanup import (
        cleanup_expired_cards,
        notify_expiring_cards,
    )

    await message.answer("⏳ Запускаю очистку и уведомления...")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        notify_stats = await notify_expiring_cards(bot, session)
        cleanup_stats = await cleanup_expired_cards(session)
        await session.commit()
    finally:
        await bot.session.close()

    await message.answer(
        f"✅ <b>Готово</b>\n\n"
        f"📬 Уведомлений о скором удалении: "
        f"<b>{notify_stats['sent']}</b> "
        f"(найдено {notify_stats['found']})\n"
        f"⌛ Помечено просроченных: <b>{cleanup_stats['expired']}</b>\n"
        f"🗑 Удалено данных: <b>{cleanup_stats['deleted']}</b>"
    )


# ============ Бэкап вручную ============

@router.message(Command("backup"))
async def cmd_backup(message: Message, user: User):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    from app.services.backups import make_backup, cleanup_old_backups

    await message.answer("⏳ Создаю бэкап...")
    backup = make_backup()
    if backup is None:
        await message.answer("❌ Не удалось создать бэкап")
        return

    deleted = cleanup_old_backups()
    size_kb = backup.stat().st_size / 1024

    await message.answer(
        f"✅ <b>Бэкап создан</b>\n\n"
        f"Файл: <code>{backup.name}</code>\n"
        f"Размер: {size_kb:.1f} КБ\n"
        + (f"Удалено старых: {deleted}\n" if deleted else "")
        + f"\nПапка: <code>data/backups/</code>"
    )


# ============ Чек-лист готовности ============

@router.message(Command("checklist"))
async def cmd_checklist(
    message: Message, session: AsyncSession, user: User
):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    await message.answer("⏳ Проверяю готовность...")

    from app.services.readiness import format_checklist, run_checklist
    from aiogram.types import (
        InlineKeyboardButton, InlineKeyboardMarkup
    )

    items = await run_checklist(session)
    text = format_checklist(items)

    # Разбиваем на части, если длинно
    if len(text) <= 4000:
        await message.answer(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔄 Обновить", callback_data="checklist:refresh"
                )],
            ]),
        )
    else:
        # Разбиваем по блокам
        chunks = text.split("\n\n")
        current = ""
        for chunk in chunks:
            if len(current) + len(chunk) + 2 > 3500:
                await message.answer(current)
                current = chunk
            else:
                current += "\n\n" + chunk if current else chunk
        if current:
            await message.answer(
                current,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(
                        text="🔄 Обновить",
                        callback_data="checklist:refresh"
                    )],
                ]),
            )


@router.callback_query(F.data == "checklist:refresh")
async def refresh_checklist(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    await callback.answer("Обновляю...")

    from app.services.readiness import format_checklist, run_checklist

    items = await run_checklist(session)
    text = format_checklist(items)

    try:
        # Telegram не даёт изменить сообщение, если текст идентичен
        await callback.message.edit_text(
            text,
            reply_markup=callback.message.reply_markup,
        )
    except Exception:
        # Текст не изменился — просто отвечаем
        pass


# ============ OG-картинки ============

@router.message(Command("regen_og"))
async def cmd_regen_og(message: Message, session: AsyncSession, user: User):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    await message.answer("⏳ Пересоздаю OG-картинки...")

    from app.services.og_generator import generate_all_og
    from app.bot_username import BOT_USERNAME

    try:
        count = await generate_all_og(session, bot_username=BOT_USERNAME)
        await message.answer(
            f"✅ <b>Готово!</b>\n\n"
            f"Создано картинок: <b>{count}</b>\n"
            f"Папка: <code>static/og/</code>\n\n"
            "⚠️ Telegram кэширует превью 24-48 ч.\n"
            "Чтобы сбросить кэш — отправьте ссылку боту @WebpageBot."
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


# ============ UTM: источники трафика ============

@router.callback_query(F.data == "admin:top_sources")
async def show_top_sources(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import func as _f

    result = await session.execute(
        select(
            User.source,
            _f.count().label("cnt"),
        )
        .where(User.source.isnot(None))
        .group_by(User.source)
        .order_by(_f.count().desc())
        .limit(15)
    )
    rows = result.all()

    if not rows:
        await callback.message.edit_text(
            "📊 <b>Источники трафика</b>\n\n"
            "Пока нет данных — пользователи приходят без UTM.",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    total_with_source = sum(r[1] for r in rows)

    lines = [
        "📊 <b>Источники трафика</b>",
        f"<i>Всего с метками: {total_with_source}</i>",
        "",
    ]
    for source, cnt in rows:
        pct = cnt * 100 // total_with_source
        bar = "█" * max(1, pct // 5)
        lines.append(f"<b>{source}</b> — {cnt} ({pct}%)")
        lines.append(f"  {bar}")

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


@router.message(Command("test_autocongrats"))
async def cmd_test_autocongrats(
    message: Message, session: AsyncSession, user: User
):
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ Только для администратора.")
        return

    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode
    from app.config import settings as _s
    from app.services.auto_congrats import notify_upcoming_reminders

    await message.answer("⏳ Проверяю автопоздравления...")

    bot = Bot(
        token=_s.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        stats = await notify_upcoming_reminders(
            bot, session, days_before=3
        )
        await session.commit()
    finally:
        await bot.session.close()

    await message.answer(
        f"✅ <b>Готово</b>\n\n"
        f"Найдено (событий через 3 дня): <b>{stats['found']}</b>\n"
        f"Отправлено: <b>{stats['sent']}</b>\n"
        f"Ошибок: <b>{stats['errors']}</b>\n\n"
        "<i>Для теста: создайте напоминание на 'сегодня + 3 дня' "
        "и запустите эту команду.</i>"
    )


# ============ Отзывы в админке (пересоздано) ============

@router.callback_query(F.data == "admin:reviews_list")
async def admin_reviews_list(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy.orm import selectinload
    from app.models import Review
    from app.bot.keyboards.reviews import admin_reviews_list_keyboard

    try:
        result = await session.execute(
            select(Review)
            .options(selectinload(Review.user))
            .order_by(Review.created_at.desc())
            .limit(50)
        )
        reviews = result.scalars().all()
    except Exception as e:
        import logging
        logging.getLogger("admin").exception("Reviews list error: %s", e)
        await callback.message.edit_text(
            f"❌ Ошибка загрузки отзывов: {e}",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    if not reviews:
        await callback.message.edit_text(
            "⭐ <b>Отзывов пока нет</b>",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    items = []
    for r in reviews:
        items.append({
            "id": r.id,
            "rating": r.rating or 0,
            "text": r.text or "",
            "is_published": bool(r.is_published),
        })

    try:
        await callback.message.edit_text(
            f"⭐ <b>Отзывы ({len(reviews)})</b>\n\n"
            "✅ — опубликован, ⏸ — на модерации.\n"
            "Нажмите на отзыв для управления.",
            reply_markup=admin_reviews_list_keyboard(items),
        )
    except Exception as e:
        import logging
        logging.getLogger("admin").exception("Reviews render error: %s", e)
        await callback.message.answer(
            f"❌ Ошибка отображения: {e}"
        )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:review_view:"))
async def admin_review_view(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy.orm import selectinload
    from app.models import Review
    from app.bot.keyboards.reviews import (
        admin_review_actions_keyboard, STARS,
    )

    review_id = int(callback.data.split(":")[2])
    try:
        result = await session.execute(
            select(Review)
            .options(selectinload(Review.user))
            .where(Review.id == review_id)
        )
        review = result.scalar_one_or_none()
    except Exception as e:
        await callback.answer(f"Ошибка: {e}", show_alert=True)
        return

    if review is None:
        await callback.answer("Отзыв не найден", show_alert=True)
        return

    name = "Аноним"
    try:
        if review.user and review.user.first_name:
            name = review.user.first_name
    except Exception:
        pass

    status = "✅ опубликован" if review.is_published else "⏸ на модерации"
    stars = STARS.get(review.rating or 0, "?")
    created = (
        review.created_at.strftime("%d.%m.%Y %H:%M")
        if review.created_at else "—"
    )

    await callback.message.edit_text(
        f"<b>Отзыв от {name}</b>\n"
        f"{stars} · {status}\n"
        f"<i>{created}</i>\n\n"
        f"{review.text or '(без текста)'}",
        reply_markup=admin_review_actions_keyboard(
            review.id, bool(review.is_published)
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:review_toggle:"))
async def admin_review_toggle(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from app.models import Review

    review_id = int(callback.data.split(":")[2])
    review = await session.get(Review, review_id)
    if review is None:
        await callback.answer("Не найден", show_alert=True)
        return

    review.is_published = not review.is_published
    await session.flush()
    await callback.answer(
        "✅ Опубликован" if review.is_published else "⏸ Скрыт"
    )
    await admin_review_view(callback, session)


@router.callback_query(F.data.startswith("admin:review_delete:"))
async def admin_review_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from app.models import Review

    review_id = int(callback.data.split(":")[2])
    review = await session.get(Review, review_id)
    if review is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await session.delete(review)
    await session.flush()

    await callback.message.edit_text(
        "🗑 Отзыв удалён.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Удалено")
