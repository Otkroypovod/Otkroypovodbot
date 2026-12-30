"""Загрузка фото и GIF в WebApp-открытку (только в preview)."""

import io
import logging
import uuid
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.states import WebAppCardStates
from app.config import settings
from app.models import CardMedia, User, UserCard
from app.services.media import MEDIA_DIR, download_and_process_photo

router = Router(name="media_upload")
log = logging.getLogger("media_upload")


@router.message(WebAppCardStates.preview, F.photo)
async def handle_photo(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
):
    data = await state.get_data()
    draft_id = data.get("_draft_public_id")
    if not draft_id:
        await message.answer("❌ Черновик не найден. Создайте открытку заново.")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == draft_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        await message.answer("❌ Черновик не найден")
        return

    count = (await session.execute(
        select(func.count()).select_from(CardMedia)
        .where(CardMedia.card_id == card.id)
        .where(CardMedia.media_type == "photo")
    )).scalar_one()

    max_photos = settings.media_max_photos
    if count >= max_photos:
        await message.answer(
            f"⚠️ Максимум {max_photos} фото. "
            "Нажмите «🗑 Удалить все фото» и загрузите заново."
        )
        return

    processing = await message.answer("⏳ Обрабатываю фото...")

    photo = message.photo[-1]
    result = await download_and_process_photo(
        bot=message.bot,
        file_id=photo.file_id,
        card_public_id=card.public_id,
        order_index=count,
    )

    try:
        await processing.delete()
    except Exception:
        pass

    if result is None:
        await message.answer("❌ Не удалось обработать фото. Попробуйте другое.")
        return

    media = CardMedia(
        card_id=card.id,
        media_type="photo",
        filename=result["filename"],
        order_index=count,
        tg_file_id=photo.file_id,
        width=result["width"],
        height=result["height"],
        size_bytes=result["size_bytes"],
    )
    session.add(media)
    await session.flush()

    new_count = count + 1
    await message.answer(
        f"✅ Фото добавлено ({new_count}/{max_photos}).\n\n"
        + ("Пришлите ещё или нажмите «↩️ Готово»."
           if new_count < max_photos else
           "Это последнее. Нажмите «↩️ Готово, к предпросмотру».")
    )


@router.message(WebAppCardStates.preview, F.animation)
async def handle_gif(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
):
    """Принимает GIF (Telegram animation = mp4)."""
    data = await state.get_data()
    draft_id = data.get("_draft_public_id")
    if not draft_id:
        await message.answer("❌ Черновик не найден")
        return

    card = (await session.execute(
        select(UserCard)
        .where(UserCard.public_id == draft_id)
        .where(UserCard.user_id == user.id)
    )).scalar_one_or_none()
    if card is None:
        await message.answer("❌ Черновик не найден")
        return

    # Удаляем существующий GIF (только 1 разрешён)
    existing = (await session.execute(
        select(CardMedia)
        .where(CardMedia.card_id == card.id)
        .where(CardMedia.media_type == "gif")
    )).scalar_one_or_none()

    if existing:
        # Удаляем файл
        old_path = MEDIA_DIR / existing.filename if existing.filename else None
        if old_path and old_path.exists():
            try:
                old_path.unlink()
            except Exception:
                pass
        await session.delete(existing)
        await session.flush()

    processing = await message.answer("⏳ Обрабатываю GIF...")

    anim = message.animation

    # Проверка размера (лимит 20 МБ)
    if anim.file_size and anim.file_size > settings.media_max_size_mb * 1024 * 1024:
        await processing.edit_text(
            f"⚠️ GIF больше {settings.media_max_size_mb} МБ. "
            "Пришлите меньший."
        )
        return

    try:
        bot_file = await message.bot.get_file(anim.file_id)
        buf = io.BytesIO()
        await message.bot.download_file(bot_file.file_path, destination=buf)
        buf.seek(0)

        # Сохраняем как .mp4 (Telegram animation = mp4)
        filename_short = f"gif_{uuid.uuid4().hex[:12]}.mp4"
        card_dir = MEDIA_DIR / card.public_id
        card_dir.mkdir(parents=True, exist_ok=True)
        target = card_dir / filename_short

        with open(target, "wb") as f:
            f.write(buf.read())

        rel_filename = f"{card.public_id}/{filename_short}"

        media = CardMedia(
            card_id=card.id,
            media_type="gif",
            filename=rel_filename,
            tg_file_id=anim.file_id,
            width=anim.width,
            height=anim.height,
            size_bytes=target.stat().st_size,
        )
        session.add(media)
        await session.flush()

        await processing.edit_text(
            "✅ GIF добавлен.\n\n"
            "Нажмите «↩️ Готово, к предпросмотру» или пришлите другой GIF для замены."
        )
    except Exception as e:
        log.exception("GIF download error: %s", e)
        await processing.edit_text(
            "❌ Не удалось обработать GIF. Попробуйте другой."
        )
