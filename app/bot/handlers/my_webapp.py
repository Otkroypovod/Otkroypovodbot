"""Раздел «Мои WebApp-открытки» для пользователя."""

from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.config import settings
from app.models import User, UserCard

router = Router(name="my_webapp")

STATUS_LABELS = {
    "draft": "🟡 Черновик",
    "pending_payment": "🟠 Ожидает оплаты",
    "published": "🟢 Опубликована",
    "responded": "💌 Есть ответ",
    "expired": "⌛ Просрочена",
    "deleted": "🗑 Удалена",
}


def _status_label(s: str) -> str:
    return STATUS_LABELS.get(s, s)


def _list_keyboard(cards: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for c in cards:
        emoji = c["status_emoji"]
        title = c["title"] or "Открытка"
        kb.row(InlineKeyboardButton(
            text=f"{emoji} {title} · {c['responses']} отв.",
            callback_data=f"mycard:view:{c['public_id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def _card_keyboard(card: UserCard) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    if card.status in ("published", "responded"):
        url = f"{settings.web_base_url}/card-view/{card.public_id}"
        kb.row(InlineKeyboardButton(text="🔗 Открыть ссылку", url=url))
        kb.row(InlineKeyboardButton(
            text="📤 Поделиться",
            switch_inline_query=f"Тебе открытка! {url}",
        ))

    kb.row(InlineKeyboardButton(
        text="🗑 Удалить открытку",
        callback_data=f"mycard:delete:{card.public_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="menu:my_cards"
    ))
    return kb.as_markup()


def _confirm_delete_keyboard(public_id: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, удалить",
            callback_data=f"mycard:confirm_delete:{public_id}",
        ),
        InlineKeyboardButton(
            text="← Отмена",
            callback_data=f"mycard:view:{public_id}",
        ),
    )
    return kb.as_markup()


def _no_cards_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🎨 Создать открытку", callback_data="menu:main"
    ))
    return kb.as_markup()


# ============ Список ============

@router.callback_query(F.data == "menu:my_cards")
async def list_my_cards(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    result = await session.execute(
        select(UserCard)
        .where(UserCard.user_id == user.id)
        .where(UserCard.status != "draft")  # черновики не показываем
        .order_by(desc(UserCard.created_at))
        .limit(30)
    )
    cards = result.scalars().all()

    if not cards:
        await callback.message.answer(
            "🎨 <b>Мои открытки</b>\n\n"
            "Вы ещё не создавали открыток через конструктор.\n\n"
            "Выберите категорию в главном меню → "
            "«🎨 Создать свою открытку».",
            reply_markup=_no_cards_keyboard(),
        )
        return

    # Статистика
    published = sum(
        1 for c in cards if c.status in ("published", "responded")
    )
    responded = sum(1 for c in cards if c.status == "responded")
    total_responses = sum(c.response_count or 0 for c in cards)

    header = (
        f"🎨 <b>Мои открытки ({len(cards)})</b>\n\n"
        f"✅ Опубликовано: {published} · "
        f"💌 С ответами: {responded} · "
        f"Всего ответов: {total_responses}\n\n"
    )

    items = []
    for c in cards:
        emoji = _status_label(c.status).split()[0]
        # Заголовок — recipient_name из config
        cfg = c.config_json or {}
        title = cfg.get("recipient_name", "")
        items.append({
            "public_id": c.public_id,
            "title": title,
            "status_emoji": emoji,
            "responses": c.response_count or 0,
        })

    await callback.message.answer(
        header + "Нажмите, чтобы открыть:",
        reply_markup=_list_keyboard(items),
    )


# ============ Просмотр ============

@router.callback_query(F.data.startswith("mycard:view:"))
async def view_card(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    public_id = callback.data.split(":", 2)[2]
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()

    if card is None:
        await callback.answer("Открытка не найдена", show_alert=True)
        return

    cfg = card.config_json or {}
    recipient = cfg.get("recipient_name", "—")
    main_text = cfg.get("main_text", "")
    signature = cfg.get("signature", "")

    # Собираем информацию
    lines = [
        f"🎨 <b>Открытка для {recipient}</b>",
        f"<code>{card.public_id[:8]}</code>",
        "",
    ]

    if card.status in ("published", "responded"):
        if card.paid_at:
            lines.append(
                f"💰 Оплачено: {card.paid_at.strftime('%d.%m.%Y')}"
            )
        if card.expires_at:
            lines.append(
                f"⏳ Ссылка действует до: "
                f"{card.expires_at.strftime('%d.%m.%Y')}"
            )
        if card.delete_at:
            lines.append(
                f"🗑 Данные хранятся до: "
                f"{card.delete_at.strftime('%d.%m.%Y')}"
            )

    lines.append("")
    lines.append(f"📊 Статус: {_status_label(card.status)}")
    lines.append(f"💌 Ответов: <b>{card.response_count or 0}</b>")

    # Если есть ответы — показываем
    if card.response_json:
        lines.append("")
        lines.append("<b>Ответы:</b>")
        questions = card.questions_json or []
        for q in questions:
            qid = q.get("id")
            label = q.get("text", qid)
            val = card.response_json.get(qid, "—")
            if isinstance(val, list):
                val = ", ".join(val)
            lines.append(f"<b>{label}</b>")
            lines.append(f"  → {val}")

    await callback.message.answer(
        "\n".join(lines),
        reply_markup=_card_keyboard(card),
    )


# ============ Удаление ============

@router.callback_query(F.data.startswith("mycard:delete:"))
async def ask_delete(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    public_id = callback.data.split(":", 2)[2]
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()

    if card is None:
        await callback.answer("Не найдена", show_alert=True)
        return

    await callback.message.edit_text(
        "⚠️ <b>Удалить открытку?</b>\n\n"
        "Ссылка перестанет работать, ответы получателей удалятся.\n"
        "Действие нельзя отменить.",
        reply_markup=_confirm_delete_keyboard(public_id),
    )


@router.callback_query(F.data.startswith("mycard:confirm_delete:"))
async def do_delete(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    public_id = callback.data.split(":", 2)[2]
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()

    if card is None:
        await callback.answer("Не найдена", show_alert=True)
        return

    card.config_json = {}
    card.questions_json = None
    card.response_json = None
    card.status = "deleted"
    card.expires_at = datetime.now(timezone.utc)
    await session.flush()

    await callback.message.edit_text(
        "🗑 Открытка удалена. Данные стёрты с сервера.",
        reply_markup=await get_main_menu_keyboard(session),
    )
