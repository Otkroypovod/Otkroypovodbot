from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

STATUS_LABELS = {
    "draft": "🟡 Черновик",
    "pending_payment": "🟠 Ожидает оплаты",
    "paid": "🟢 Оплачен",
    "delivered": "✅ Доставлен",
}

STATUS_EMOJI = {
    "draft": "🟡",
    "pending_payment": "🟠",
    "paid": "🟢",
    "delivered": "✅",
}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def orders_list_keyboard(
    orders: list[dict], bonus_balance: int = 0
) -> InlineKeyboardMarkup:
    """Список заказов: кнопка на каждый + быстрые действия."""
    kb = InlineKeyboardBuilder()
    for o in orders:
        price_label = (
            "🎁 Бесплатно" if o["amount"] == 0 else f"{o['amount']} ₽"
        )
        emoji = STATUS_EMOJI.get(o["status"], "•")
        kb.row(
            InlineKeyboardButton(
                text=(
                    f"{emoji} {o['title']} · {price_label}"
                ),
                callback_data=f"order_view:{o['public_id']}",
            )
        )
    if bonus_balance and bonus_balance > 0:
        kb.row(InlineKeyboardButton(
            text=f"🎁 Абонемент: {bonus_balance} откр. — списать",
            callback_data="menu:subscription",
        ))
    kb.row(
        InlineKeyboardButton(
            text="🎨 Создать новую открытку", callback_data="menu:main"
        )
    )
    return kb.as_markup()


def order_detail_keyboard(
    public_id: str, occasion: str, status: str = "paid"
) -> InlineKeyboardMarkup:
    """Карточка заказа: открыть, повторить, удалить, назад."""
    kb = InlineKeyboardBuilder()
    if status in ("paid", "delivered"):
        kb.row(
            InlineKeyboardButton(
                text="🔗 Открыть открытку",
                callback_data=f"order_open:{public_id}",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="🔄 Повторить заказ",
            callback_data=f"order_repeat:{public_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="🗑 Удалить заказ",
            callback_data=f"order_delete:{public_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="← К списку заказов", callback_data="menu:orders"
        )
    )
    return kb.as_markup()


def no_orders_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🎨 Создать первую открытку", callback_data="menu:main"
        )
    )
    return kb.as_markup()


def back_to_orders_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="← К списку заказов", callback_data="menu:orders"
        )
    )
    return kb.as_markup()


def confirm_delete_keyboard(public_id: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, удалить",
            callback_data=f"order_confirm_delete:{public_id}",
        ),
        InlineKeyboardButton(
            text="← Отмена",
            callback_data=f"order_view:{public_id}",
        ),
    )
    return kb.as_markup()
