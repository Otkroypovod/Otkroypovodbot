from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.my_orders import (
    back_to_orders_keyboard,
    confirm_delete_keyboard,
    no_orders_keyboard,
    order_detail_keyboard,
    orders_list_keyboard,
    status_label,
)
from app.bot.states import OrderStates
from app.config import settings
from app.models import Order, User

router = Router(name="my_orders")


def _build_order_text(order: Order) -> str:
    """Формирует текст карточки заказа с полями из JSON."""
    d = order.data or {}
    template_title = order.template.title if order.template else "Открытка"

    lines = [
        f"<b>{template_title}</b>",
        f"<code>{order.public_id[:8]}</code>",
        "",
    ]

    for key, value in d.items():
        if key.startswith("_"):
            continue
        if isinstance(value, list):
            value = ", ".join(value) if value else "—"
        if not value:
            continue
        label = key.replace("_", " ").capitalize()
        lines.append(f"<b>{label}:</b> {value}")

    lines.append("")
    if order.amount == 0:
        lines.append("💰 <b>🎁 Бесплатно</b>")
    else:
        lines.append(f"💰 <b>{int(order.amount)} ₽</b>")

    if order.promo_code:
        lines.append(f"🎟 Промокод: <code>{order.promo_code}</code>")

    lines.append(f"Статус: {status_label(order.status)}")
    lines.append(f"Создан: {order.created_at.strftime('%d.%m.%Y %H:%M')}")

    return "\n".join(lines)


@router.callback_query(F.data == "menu:orders")
async def show_orders(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    result = await session.execute(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(desc(Order.created_at))
        .limit(30)
    )
    orders = result.scalars().all()

    if not orders:
        await callback.message.answer(
            "📦 <b>Мои заказы</b>\n\n"
            "У вас пока нет заказов.\n\n"
            "Создайте первую открытку — и она появится здесь!",
            reply_markup=no_orders_keyboard(),
        )
        return

    # Счётчик по статусам
    paid_count = sum(1 for o in orders if o.status in ("paid", "delivered"))
    pending_count = sum(1 for o in orders if o.status == "pending_payment")
    total_spent = sum(
        int(o.amount) for o in orders if o.status in ("paid", "delivered")
    )

    items = [
        {
            "public_id": o.public_id,
            "title": o.template.title if o.template else "Открытка",
            "amount": int(o.amount),
            "status": o.status,
        }
        for o in orders
    ]

    header = f"📦 <b>Мои заказы</b> ({len(orders)})\n"
    if paid_count:
        header += f"✅ Оплачено: {paid_count} · 💰 Потрачено: {total_spent} ₽\n"
    if pending_count:
        header += f"🟠 Ожидают оплаты: {pending_count}\n"
    header += "\n"

    # Баланс абонемента
    bonus = user.bonus_postcards or 0
    if bonus:
        header += f"🎁 Доступно открыток из абонемента: <b>{bonus}</b>\n\n"

    await callback.message.answer(
        header + "Выберите заказ для просмотра:",
        reply_markup=orders_list_keyboard(items, bonus_balance=bonus),
    )


@router.callback_query(F.data.startswith("order_view:"))
async def show_order_detail(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    public_id = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(Order)
        .where(Order.public_id == public_id)
        .where(Order.user_id == user.id)
    )
    order = result.scalar_one_or_none()

    if order is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    occasion = order.template.occasion if order.template else ""
    await callback.message.answer(
        _build_order_text(order),
        reply_markup=order_detail_keyboard(
            order.public_id, occasion, order.status
        ),
    )


@router.callback_query(F.data.startswith("order_open:"))
async def open_order(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    public_id = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(Order)
        .where(Order.public_id == public_id)
        .where(Order.user_id == user.id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    card_url = f"{settings.web_base_url}/card/{order.public_id}"

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    await callback.message.answer(
        f"🔗 <b>Ваша открытка:</b>\n<code>{card_url}</code>\n\n"
        "Скопируйте ссылку и перешлите её получателю.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Открыть", url=card_url)],
        ]),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("order_repeat:"))
async def repeat_order(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    state: FSMContext,
):
    """Создаёт копию заказа с тем же шаблоном и данными."""
    public_id = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(Order)
        .where(Order.public_id == public_id)
        .where(Order.user_id == user.id)
    )
    old = result.scalar_one_or_none()
    if old is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    if old.template is None:
        await callback.answer("Шаблон удалён", show_alert=True)
        return

    template = old.template
    if not template.is_active:
        await callback.answer(
            "Этот шаблон больше недоступен", show_alert=True
        )
        return

    # Сохраняем новый state — как будто только что выбрали шаблон
    await state.clear()
    await state.update_data(
        template_id=template.id,
        template_title=template.title,
        template_occasion=template.occasion,
        template_price=int(template.price),
        field_idx=0,
        # Предзаполненные данные из старого заказа
        **(old.data or {}),
    )

    # Переходим к предпросмотру сразу (данные уже есть)
    from app.bot.handlers.order import show_preview
    await show_preview(callback, state)
    await callback.answer("Заказ скопирован")


@router.callback_query(F.data.startswith("order_delete:"))
async def confirm_delete(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    public_id = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(Order)
        .where(Order.public_id == public_id)
        .where(Order.user_id == user.id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    await callback.message.edit_text(
        "⚠️ Удалить этот заказ?\n\n"
        "Открытка станет недоступна по ссылке. "
        "Действие нельзя отменить.",
        reply_markup=confirm_delete_keyboard(order.public_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("order_confirm_delete:"))
async def do_delete(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    public_id = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(Order)
        .where(Order.public_id == public_id)
        .where(Order.user_id == user.id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    await session.delete(order)
    await session.flush()

    await callback.message.edit_text(
        "🗑 Заказ удалён.\n\nВернуться к списку?",
        reply_markup=back_to_orders_keyboard(),
    )
    await callback.answer("Удалено")
