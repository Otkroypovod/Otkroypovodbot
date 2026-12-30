"""WebApp-открытки: draft_id → preview → фото → оплата."""

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.states import WebAppCardStates
from app.config import settings
from app.models import CardMedia, User, UserCard
from app.services.media import delete_card_media

router = Router(name="webapp_cards")
log = logging.getLogger("webapp_cards")


async def _count_photos(session: AsyncSession, card_id: int) -> int:
    result = await session.execute(
        select(func.count()).select_from(CardMedia)
        .where(CardMedia.card_id == card_id)
        .where(CardMedia.media_type == "photo")
    )
    return result.scalar_one() or 0


async def _get_photos_list(session: AsyncSession, card_id: int) -> list:
    """Возвращает список фото открытки (id, filename, order_index)."""
    from app.models import CardMedia
    result = await session.execute(
        select(CardMedia)
        .where(CardMedia.card_id == card_id)
        .where(CardMedia.media_type == "photo")
        .order_by(CardMedia.order_index, CardMedia.id)
    )
    items = result.scalars().all()
    return [
        {"id": m.id, "filename": m.filename, "order": m.order_index}
        for m in items
    ]


async def _send_preview(
    target,
    card: UserCard,
    session: AsyncSession,
    state: FSMContext,
    edit: bool = False,
):
    """Отправляет/редактирует сообщение с preview открытки.

    target — Message или CallbackQuery.message.
    edit=True — попытаться edit_text, иначе answer.
    """
    photos_count = await _count_photos(session, card.id)
    max_photos = settings.media_max_photos

    cfg = card.config_json or {}
    meta = cfg.get("meta") or {}
    recipient = cfg.get("recipient_name", "—")
    main_text = cfg.get("main_text", "")

    lines = ["👁 <b>Предпросмотр открытки</b>", ""]
    lines.append(f"<b>Кому:</b> {recipient}")
    if main_text:
        lines.append(f"<b>Текст:</b> {main_text}")
    if cfg.get("signature"):
        lines.append(f"<b>Подпись:</b> {cfg['signature']}")

    # Доп. поля
    skip = {"version", "occasion", "generator_code", "recipient_name",
            "main_text", "signature", "meta"}
    extra = [(k, v) for k, v in cfg.items() if k not in skip and v]
    if extra:
        lines.append("")
        for k, v in extra:
            if k == "animation":
                continue  # покажем отдельно ниже
            label = k.replace("_", " ").capitalize()
            lines.append(f"<b>{label}:</b> {v}")

    # Анимация
    anim_val = cfg.get("animation")
    if anim_val:
        lines.append(f"🎬 <b>Анимация:</b> {anim_val}")

    # Пакет приглашений
    bundle_ids = cfg.get("bundle_public_ids")
    if bundle_ids and len(bundle_ids) > 1:
        lines.append("")
        lines.append(f"📦 <b>Пакет из {len(bundle_ids)} приглашений</b>")
        lines.append("<i>После оплаты получите 5 отдельных ссылок</i>")

    # GIF (один)
    gif_exists = (await session.execute(
        select(func.count()).select_from(CardMedia)
        .where(CardMedia.card_id == card.id)
        .where(CardMedia.media_type == "gif")
    )).scalar_one() > 0

    # Список фото
    photos_list = await _get_photos_list(session, card.id)

    # Фото
    lines.append("")
    if photos_count > 0:
        lines.append(f"📷 <b>Фото: {photos_count}/{max_photos}</b>")
        for i, p in enumerate(photos_list, 1):
            lines.append(f"   {i}. Фото №{i}")
    else:
        lines.append(f"📷 Фото: 0/{max_photos}")
    lines.append(f"🎬 GIF: {'✅ есть' if gif_exists else '— нет'}")

    lines.append("")
    lines.append(f"💰 К оплате: <b>{int(card.amount)} ₽</b>")

    preview_url = f"{settings.web_base_url}/preview/{card.public_id}"

    buttons = []
    if photos_count < max_photos:
        buttons.append([InlineKeyboardButton(
            text=f"📷 Добавить фото ({photos_count}/{max_photos})",
            callback_data="webapp:add_photo",
        )])
    if photos_count > 0:
        # Кнопки для каждого фото
        photo_buttons = []
        for i, p in enumerate(photos_list, 1):
            photo_buttons.append(InlineKeyboardButton(
                text=f"🗑 Фото №{i}",
                callback_data=f"webapp:delete_photo:{p['id']}",
            ))
        # По 2 в ряд
        for i in range(0, len(photo_buttons), 2):
            buttons.append(photo_buttons[i:i+2])
        buttons.append([InlineKeyboardButton(
            text="🗑 Удалить все фото",
            callback_data="webapp:clear_photos",
        )])
    # GIF
    if not gif_exists:
        buttons.append([InlineKeyboardButton(
            text="🎬 Добавить GIF",
            callback_data="webapp:add_gif",
        )])
    else:
        buttons.append([InlineKeyboardButton(
            text="🔄 Заменить GIF",
            callback_data="webapp:add_gif",
        )])
        buttons.append([InlineKeyboardButton(
            text="🗑 Удалить GIF",
            callback_data="webapp:delete_gif",
        )])
    buttons.append([InlineKeyboardButton(
        text="👁 Открыть предпросмотр", url=preview_url,
    )])
    buttons.append([InlineKeyboardButton(
        text="💰 Оплатить", callback_data="webapp:pay",
    )])
    buttons.append([InlineKeyboardButton(
        text="❌ Отменить", callback_data="webapp:cancel",
    )])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    text = "\n".join(lines)

    if edit:
        try:
            await target.edit_text(text, reply_markup=kb)
            return
        except Exception:
            pass
    await target.answer(text, reply_markup=kb)


@router.message(F.web_app_data)
async def handle_webapp_data(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    raw = message.web_app_data.data
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        await message.answer("❌ Ошибка: невалидный JSON")
        return

    draft_id = data.get("draft_id")
    if not draft_id:
        await message.answer("❌ Ошибка: нет draft_id")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == draft_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()

    if card is None:
        await message.answer("❌ Черновик не найден")
        return
    if card.status != "draft":
        await message.answer("❌ Эта открытка уже создана")
        return

    await state.update_data(_draft_public_id=card.public_id)
    await state.set_state(WebAppCardStates.preview)
    await _send_preview(message, card, session, state)


@router.callback_query(F.data == "webapp:add_photo", WebAppCardStates.preview)
async def add_photo_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer()

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    if not public_id:
        await callback.message.answer("❌ Черновик не найден")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        await callback.message.answer("❌ Открытка не найдена")
        return

    count = await _count_photos(session, card.id)
    max_photos = settings.media_max_photos

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="↩️ Готово, к предпросмотру",
            callback_data="webapp:back_to_preview",
        )],
    ])

    await callback.message.answer(
        f"📷 <b>Добавление фото ({count}/{max_photos})</b>\n\n"
        "Отправь фото одним сообщением. Можно несколько подряд.\n\n"
        "⚠️ Бот автоматически сожмёт и удалит лишние данные (EXIF).\n"
        "После добавления нажми «Готово» — вернёшься к предпросмотру.",
        reply_markup=kb,
    )


@router.callback_query(F.data == "webapp:back_to_preview", WebAppCardStates.preview)
async def back_to_preview(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer()

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        return

    try:
        await callback.message.delete()
    except Exception:
        pass

    await _send_preview(callback.message, card, session, state, edit=False)


@router.callback_query(F.data == "webapp:clear_photos", WebAppCardStates.preview)
async def clear_photos(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer("Удаляю...")

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        return

    # Удаляем файлы
    delete_card_media(card.public_id)
    # Удаляем записи
    from sqlalchemy import delete as _delete
    await session.execute(
        _delete(CardMedia).where(CardMedia.card_id == card.id)
    )
    await session.flush()

    await _send_preview(callback.message, card, session, state, edit=True)


@router.callback_query(F.data == "webapp:pay", WebAppCardStates.preview)
async def pay_webapp_card(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    """Создаёт платёж Robokassa; публикация выполняется только по ResultURL."""
    await callback.answer("Готовлю оплату...")

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    if not public_id:
        await callback.message.edit_text("❌ Черновик не найден")
        await state.clear()
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        await callback.message.edit_text("❌ Открытка не найдена")
        await state.clear()
        return

    if card.status == "published":
        await callback.message.edit_text("Эта открытка уже оплачена и опубликована.")
        await state.clear()
        return

    from app.payments.robokassa import is_enabled, build_payment_url
    if not is_enabled():
        await callback.message.edit_text(
            "⚠️ <b>Оплата временно недоступна</b>\\n\\n"
            "Проверьте настройки Robokassa и выбранный режим оплаты."
        )
        return

    # Отдельный диапазон InvId для WebApp-карточек, чтобы не пересекаться
    # с числовыми ID заказов каталога.
    invoice_id = 1_000_000_000 + card.id
    cfg = dict(card.config_json or {})
    cfg["robokassa_inv_id"] = invoice_id
    card.config_json = cfg
    card.status = "pending_payment"
    await session.flush()

    payment_url = build_payment_url(
        order_id=invoice_id,
        amount=card.amount,
        description=f"Открытка для {cfg.get('recipient_name', '')}",
    )
    await callback.message.edit_text(
        "💳 <b>Открытка ожидает оплаты</b>\\n\\n"
        f"💰 К оплате: <b>{card.amount:.2f} ₽</b>\\n\\n"
        "Нажмите кнопку ниже, чтобы перейти на защищённую страницу "
        "Robokassa. Ссылка на открытку появится в боте после "
        "подтверждения платежа.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text=f"💳 Оплатить {card.amount:.2f} ₽",
                url=payment_url,
            )],
        ]),
    )
    await state.clear()


@router.callback_query(F.data == "webapp:cancel", WebAppCardStates.preview)
async def cancel_webapp_card(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    data = await state.get_data()
    public_id = data.get("_draft_public_id")

    if public_id:
        card = (await session.execute(
            select(UserCard)
            .where(UserCard.public_id == public_id)
            .where(UserCard.user_id == user.id)
        )).scalar_one_or_none()
        if card is not None:
            delete_card_media(card.public_id)
            await session.delete(card)
            await session.flush()

    await state.clear()
    from app.bot.keyboards.catalog import get_main_menu_keyboard
    await callback.message.edit_text(
        "❌ Открытка отменена.",
        reply_markup=await get_main_menu_keyboard(session),
    )
    await callback.answer()


@router.callback_query(F.data == "webapp:add_gif", WebAppCardStates.preview)
async def add_gif_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer()

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    if not public_id:
        await callback.message.answer("❌ Черновик не найден")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        return

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="↩️ Готово, к предпросмотру",
            callback_data="webapp:back_to_preview",
        )],
    ])

    await callback.message.answer(
        "🎬 <b>Добавление GIF</b>\n\n"
        "Пришлите GIF одним сообщением.\n\n"
        "⚠️ Telegram присылает GIF как видео (mp4) — это нормально.\n"
        "Размер — до 20 МБ.\n\n"
        "После добавления нажмите «↩️ Готово».",
        reply_markup=kb,
    )


@router.callback_query(F.data == "webapp:delete_gif", WebAppCardStates.preview)
async def delete_gif(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer("Удаляю...")

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        return

    gif = (await session.execute(
        select(CardMedia)
        .where(CardMedia.card_id == card.id)
        .where(CardMedia.media_type == "gif")
    )).scalar_one_or_none()

    if gif:
        if gif.filename:
            old_path = Path("static/media") / gif.filename
            if old_path.exists():
                try:
                    old_path.unlink()
                except Exception:
                    pass
        await session.delete(gif)
        await session.flush()

    await _send_preview(callback.message, card, session, state, edit=True)


@router.callback_query(F.data.startswith("webapp:delete_photo:"))
async def delete_single_photo(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    await callback.answer("Удаляю фото...")

    photo_id = int(callback.data.split(":")[2])

    data = await state.get_data()
    public_id = data.get("_draft_public_id")
    if not public_id:
        await callback.message.answer("❌ Черновик не найден")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == public_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        return

    # Найти фото
    photo = (await session.execute(
        select(CardMedia)
        .where(CardMedia.id == photo_id)
        .where(CardMedia.card_id == card.id)
        .where(CardMedia.media_type == "photo")
    )).scalar_one_or_none()

    if photo is None:
        await callback.answer("Фото не найдено", show_alert=True)
        return

    # Удалить файл
    if photo.filename:
        from app.services.media import MEDIA_DIR
        file_path = MEDIA_DIR / photo.filename
        if file_path.exists():
            try:
                file_path.unlink()
            except Exception as e:
                log.warning("Не удалось удалить файл %s: %s", file_path, e)

    # Удалить запись
    await session.delete(photo)
    await session.flush()

    # Обновить preview
    await _send_preview(callback.message, card, session, state, edit=True)
