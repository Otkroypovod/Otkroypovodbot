"""Админка для WebApp-генераторов."""

import logging
import uuid
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.admin import admin_main_keyboard
from app.bot.keyboards.admin_generators import (
    confirm_delete_generator_keyboard,
    generator_actions_keyboard,
    generator_cancel_keyboard,
    generator_occasions_keyboard,
    generators_list_keyboard,
)
from app.bot.states import AdminGeneratorStates
from app.config import settings
from app.models import GeneratorTemplate, MenuSection

router = Router(name="admin_generators")
log = logging.getLogger("admin_generators")

GENERATORS_DIR = Path("static/generators")


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


def _card_text(g: GeneratorTemplate) -> str:
    return (
        f"🎨 <b>{g.title}</b>\n\n"
        f"Код: <code>{g.code}</code>\n"
        f"Категория: {g.occasion}\n"
        f"HTML: <code>{g.html_file}</code>\n"
        f"Описание: {g.description or '—'}\n"
        f"Статус: {'✅ активен' if g.is_active else '⏸ выключен'}\n"
        f"Дефолтный: {'⭐ да' if g.is_default else '— нет'}"
    )


# ============ Список ============

@router.callback_query(F.data == "admin:generators_list")
async def list_generators(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    result = await session.execute(
        select(GeneratorTemplate).order_by(
            GeneratorTemplate.occasion, GeneratorTemplate.id
        )
    )
    gens = result.scalars().all()

    if not gens:
        await callback.message.edit_text(
            "🎨 <b>Генераторов пока нет</b>\n\n"
            "Добавьте первый — пользователи смогут создавать свои открытки.",
            reply_markup=generators_list_keyboard([]),
        )
        await callback.answer()
        return

    items = [
        {
            "id": g.id,
            "title": g.title,
            "occasion": g.occasion,
            "is_active": g.is_active,
            "is_default": g.is_default,
        }
        for g in gens
    ]
    await callback.message.edit_text(
        f"🎨 <b>Генераторы ({len(gens)})</b>\n\n"
        "⭐ — дефолтный для категории.\n"
        "Нажмите на генератор для управления.",
        reply_markup=generators_list_keyboard(items),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("gen:view:"))
async def view_generator(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await callback.message.edit_text(
        _card_text(g),
        reply_markup=generator_actions_keyboard(
            g.id, g.is_active, g.is_default
        ),
    )
    await callback.answer()


# ============ Управление ============

@router.callback_query(F.data.startswith("gen:toggle:"))
async def toggle_generator(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    g.is_active = not g.is_active
    await session.flush()
    await callback.answer("✅" if g.is_active else "⏸")
    await view_generator(callback, session)


@router.callback_query(F.data.startswith("gen:set_default:"))
async def set_default_generator(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return

    # Снимаем дефолт у всех той же категории
    await session.execute(
        update(GeneratorTemplate)
        .where(GeneratorTemplate.occasion == g.occasion)
        .values(is_default=False)
    )
    g.is_default = True
    g.is_active = True
    await session.flush()
    await callback.answer("⭐ Дефолтный")
    await view_generator(callback, session)


@router.callback_query(F.data.startswith("gen:unset_default:"))
async def unset_default_generator(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    g.is_default = False
    await session.flush()
    await callback.answer("Снят")
    await view_generator(callback, session)


@router.callback_query(F.data.startswith("gen:delete:"))
async def confirm_delete_generator(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await callback.message.edit_text(
        f"⚠️ Удалить генератор <b>{g.title}</b>?\n\n"
        "Существующие открытки останутся, но новые через "
        "этот генератор создать будет нельзя.",
        reply_markup=confirm_delete_generator_keyboard(gid),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("gen:confirm_delete:"))
async def do_delete_generator(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await session.delete(g)
    await session.flush()
    await callback.message.edit_text(
        "🗑 Генератор удалён.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Удалено")


# ============ Редактирование ============

@router.callback_query(F.data.startswith("gen:edit_title:"))
async def edit_title(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    await state.update_data(_edit_gen_id=gid)
    await state.set_state(AdminGeneratorStates.edit_title)
    await callback.message.edit_text(
        "✏️ Введите новое название генератора:",
        reply_markup=generator_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.edit_title)
async def save_title(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ От 1 до 128 символов")
        return
    data = await state.get_data()
    g = await session.get(GeneratorTemplate, data.get("_edit_gen_id"))
    if g is None:
        await message.answer("❌ Генератор не найден")
        await state.set_state(AdminGeneratorStates.in_generators)
        return
    g.title = title
    await session.flush()
    await state.set_state(AdminGeneratorStates.in_generators)
    await message.answer(
        f"✅ Название: <b>{title}</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("gen:edit_desc:"))
async def edit_desc(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    await state.update_data(_edit_gen_id=gid)
    await state.set_state(AdminGeneratorStates.edit_description)
    await callback.message.edit_text(
        "📝 Введите описание (до 500 символов) или <code>-</code> чтобы очистить:",
        reply_markup=generator_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.edit_description)
async def save_desc(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    desc = "" if text == "-" else text
    if len(desc) > 500:
        await message.answer("❌ До 500 символов")
        return
    data = await state.get_data()
    g = await session.get(GeneratorTemplate, data.get("_edit_gen_id"))
    if g is None:
        await message.answer("❌ Генератор не найден")
        await state.set_state(AdminGeneratorStates.in_generators)
        return
    g.description = desc
    await session.flush()
    await state.set_state(AdminGeneratorStates.in_generators)
    await message.answer(
        "✅ Описание обновлено",
        reply_markup=admin_main_keyboard(),
    )


# ============ Загрузка HTML ============

@router.callback_query(F.data.startswith("gen:upload_html:"))
async def prompt_upload_html(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await state.update_data(_edit_gen_id=gid)
    await state.set_state(AdminGeneratorStates.upload_html)
    await callback.message.edit_text(
        f"📄 <b>Загрузка HTML для «{g.title}»</b>\n\n"
        f"Текущий: <code>{g.html_file}</code>\n\n"
        "Отправьте <b>.html</b> файл (до 5 МБ).\n\n"
        "⚠️ Требования:\n"
        "• Использует <code>Telegram.WebApp</code>\n"
        "• В конце вызывает <code>tg.sendData(JSON.stringify(config))</code>\n"
        "• <code>config</code> соответствует schema v1\n"
        "• Не использует <code>alert()</code>/<code>confirm()</code>/<code>prompt()</code>\n\n"
        "После загрузки файл появится в static/generators/ и "
        "станет активным для этого генератора.",
        reply_markup=generator_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.upload_html, F.document)
async def receive_html(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".html"):
        await message.answer("❌ Нужен файл .html")
        return
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        await message.answer("❌ Файл больше 5 МБ")
        return

    data = await state.get_data()
    gid = data.get("_edit_gen_id")

    try:
        bot_file = await message.bot.get_file(doc.file_id)
        file_bytes = await message.bot.download_file(bot_file.file_path)
    except Exception as e:
        log.exception("Download: %s", e)
        await message.answer("❌ Не удалось скачать файл")
        return

    GENERATORS_DIR.mkdir(parents=True, exist_ok=True)
    base = Path(doc.file_name).stem
    safe = "".join(c for c in base if c.isalnum() or c in "_-")[:32]
    if not safe:
        safe = "gen"
    filename = f"{safe}_{uuid.uuid4().hex[:6]}.html"
    (GENERATORS_DIR / filename).write_bytes(file_bytes.read())

    g = await session.get(GeneratorTemplate, gid)
    if g is None:
        await message.answer("❌ Генератор не найден")
        await state.set_state(AdminGeneratorStates.in_generators)
        return
    g.html_file = filename
    await session.flush()

    await state.set_state(AdminGeneratorStates.in_generators)
    await message.answer(
        f"✅ HTML загружен: <code>{filename}</code>\n"
        f"Привязан к генератору «{g.title}»",
        reply_markup=admin_main_keyboard(),
    )


# ============ Создание нового генератора ============

@router.callback_query(F.data == "gen:add")
async def start_add_generator(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    result = await session.execute(
        select(MenuSection)
        .where(MenuSection.is_active.is_(True))
        .order_by(MenuSection.sort_order)
    )
    sections = result.scalars().all()
    if not sections:
        await callback.answer(
            "⚠️ Сначала создайте категорию", show_alert=True
        )
        return

    await state.set_state(AdminGeneratorStates.new_occasion)
    await callback.message.edit_text(
        "➕ <b>Новый генератор, шаг 1/5.</b>\n\n"
        "Выберите категорию:",
        reply_markup=generator_occasions_keyboard(sections),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("gen:new_occasion:"))
async def new_gen_occasion(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    code = callback.data.split(":")[2]
    section = (await session.execute(
        select(MenuSection).where(MenuSection.code == code)
    )).scalar_one_or_none()
    if section is None:
        await callback.answer("Категория не найдена", show_alert=True)
        return

    await state.update_data(gen_occasion=code)
    await state.set_state(AdminGeneratorStates.new_code)
    await callback.message.edit_text(
        f"<b>Шаг 2/5.</b> Категория: {section.title}\n\n"
        "Введите <b>код</b> генератора (латиница, `_`, `-`, до 64 символов):\n"
        "Пример: <code>birthday_v2</code>, <code>valentine_romantic</code>",
        reply_markup=generator_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.new_code)
async def new_gen_code(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    code = (message.text or "").strip().lower()
    if (
        not code
        or len(code) > 64
        or not code.replace("_", "").replace("-", "").isalnum()
    ):
        await message.answer(
            "❌ Код: до 64 символов, латиница, цифры, `_`, `-`"
        )
        return
    exists = (await session.execute(
        select(GeneratorTemplate).where(GeneratorTemplate.code == code)
    )).scalar_one_or_none()
    if exists:
        await message.answer("❌ Такой код уже есть. Введите другой:")
        return
    await state.update_data(gen_code=code)
    await state.set_state(AdminGeneratorStates.new_title)
    await message.answer(
        f"Код: <code>{code}</code>\n\n"
        "<b>Шаг 3/5.</b> Введите название (до 128 символов):\n"
        "Пример: «Романтичный конструктор»",
    )


@router.message(AdminGeneratorStates.new_title)
async def new_gen_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ От 1 до 128 символов")
        return
    await state.update_data(gen_title=title)
    await state.set_state(AdminGeneratorStates.new_description)
    await message.answer(
        f"Название: <b>{title}</b>\n\n"
        "<b>Шаг 4/5.</b> Введите описание (до 500 символов) "
        "или <code>-</code> чтобы пропустить:",
    )


@router.message(AdminGeneratorStates.new_description)
async def new_gen_desc(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    desc = "" if text == "-" else text
    if len(desc) > 500:
        await message.answer("❌ До 500 символов")
        return
    await state.update_data(gen_description=desc)
    await state.set_state(AdminGeneratorStates.upload_html)
    await message.answer(
        "<b>Шаг 5/5.</b> Загрузите <b>.html</b> файл (до 5 МБ).\n\n"
        "Требования:\n"
        "• <code>Telegram.WebApp</code>\n"
        "• <code>tg.sendData(JSON.stringify(config))</code> в конце\n"
        "• Не использовать <code>alert/confirm/prompt</code>",
    )


# Перехват upload_html для сценария «создание нового» (когда _edit_gen_id нет)
@router.message(AdminGeneratorStates.upload_html, F.document)
async def receive_html_for_new(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()

    # Если это создание нового (нет _edit_gen_id)
    if data.get("_edit_gen_id"):
        # Обрабатывается выше другим хэндлером
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".html"):
        await message.answer("❌ Нужен файл .html")
        return
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        await message.answer("❌ Файл больше 5 МБ")
        return

    try:
        bot_file = await message.bot.get_file(doc.file_id)
        file_bytes = await message.bot.download_file(bot_file.file_path)
    except Exception as e:
        log.exception("Download: %s", e)
        await message.answer("❌ Не удалось скачать файл")
        return

    GENERATORS_DIR.mkdir(parents=True, exist_ok=True)
    base = Path(doc.file_name).stem
    safe = "".join(c for c in base if c.isalnum() or c in "_-")[:32] or "gen"
    filename = f"{safe}_{uuid.uuid4().hex[:6]}.html"
    (GENERATORS_DIR / filename).write_bytes(file_bytes.read())

    # Есть ли уже дефолтный для этой категории?
    occasion = data["gen_occasion"]
    existing_default = (await session.execute(
        select(GeneratorTemplate).where(
            GeneratorTemplate.occasion == occasion,
            GeneratorTemplate.is_default.is_(True),
        )
    )).scalar_one_or_none()

    gen = GeneratorTemplate(
        code=data["gen_code"],
        occasion=occasion,
        title=data["gen_title"],
        description=data.get("gen_description", ""),
        html_file=filename,
        is_active=True,
        is_default=(existing_default is None),
    )
    session.add(gen)
    await session.flush()

    await state.set_state(AdminGeneratorStates.in_generators)
    default_note = (
        "⭐ Назначен дефолтным для категории."
        if gen.is_default else
        "Чтобы назначить дефолтным — откройте карточку."
    )
    await message.answer(
        f"✅ <b>Генератор создан!</b>\n\n"
        f"<b>{gen.title}</b>\n"
        f"Код: <code>{gen.code}</code>\n"
        f"Категория: {occasion}\n"
        f"HTML: <code>{filename}</code>\n\n"
        f"{default_note}",
        reply_markup=admin_main_keyboard(),
    )
