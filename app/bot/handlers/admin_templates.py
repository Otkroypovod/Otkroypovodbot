"""Редактор шаблонов: полный CRUD, загрузка HTML и meta."""

import json
import logging
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.admin import admin_confirm_delete_keyboard, admin_main_keyboard
from app.bot.keyboards.admin_templates import (
    bulk_actions_keyboard,
    confirm_bulk_hide_keyboard,
    confirm_bulk_show_keyboard,
    categories_choice_keyboard,
    categories_for_new_keyboard,
    html_files_keyboard,
    meta_json_keyboard,
    template_cancel_keyboard,
    template_edit_keyboard,
)
from app.bot.states import AdminStates
from app.config import settings
from app.models import MenuSection, PostcardTemplate, User

router = Router(name="admin_templates")

log = logging.getLogger("admin_templates")

POSTCARDS_DIR = Path("templates/postcards")


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


def _card_text(t: PostcardTemplate) -> str:
    meta_status = "✅ задан" if t.meta_json else "—"
    return (
        f"<b>{t.title}</b>\n\n"
        f"Код: <code>{t.code}</code>\n"
        f"Категория: {t.occasion}\n"
        f"Цена: <b>{int(t.price)} ₽</b>\n"
        f"Описание: {t.description}\n"
        f"HTML: <code>{t.html_template}</code>\n"
        f"Meta: {meta_status}\n"
        f"Статус: {'✅ активен' if t.is_active else '⏸ скрыт'}"
    )


# ============ Перехватываем старые обработчики ============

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
        from app.bot.keyboards.admin import admin_main_keyboard as _mk
        await callback.message.edit_text(
            "📋 <b>Шаблонов пока нет</b>\n\nДобавьте первый!",
            reply_markup=_mk(),
        )
        await callback.answer()
        return

    from aiogram.types import InlineKeyboardButton
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for t in templates:
        status = "✅" if t.is_active else "⏸"
        kb.row(InlineKeyboardButton(
            text=f"{status} {t.title} [{t.occasion}] — {int(t.price)}₽",
            callback_data=f"admin:edit_template:{t.id}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    await callback.message.edit_text(
        f"📋 <b>Все шаблоны ({len(templates)})</b>\n\n"
        "✅ — активен, ⏸ — скрыт. Нажмите для управления:",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:edit_template:"))
async def edit_template(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    t = await session.get(PostcardTemplate, template_id)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await callback.message.edit_text(
        _card_text(t),
        reply_markup=template_edit_keyboard(t.id, t.is_active),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:toggle_template:"))
async def toggle_template(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    template_id = int(callback.data.split(":")[2])
    t = await session.get(PostcardTemplate, template_id)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    t.is_active = not t.is_active
    await session.flush()
    await callback.answer("✅ Активен" if t.is_active else "⏸ Скрыт")
    await callback.message.edit_text(
        _card_text(t),
        reply_markup=template_edit_keyboard(t.id, t.is_active),
    )


@router.callback_query(F.data.startswith("admin:delete_template:"))
async def confirm_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    template_id = int(callback.data.split(":")[2])
    t = await session.get(PostcardTemplate, template_id)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await callback.message.edit_text(
        f"⚠️ Удалить шаблон <b>{t.title}</b>?\n\n"
        "Существующие заказы останутся, но новый купить нельзя.",
        reply_markup=admin_confirm_delete_keyboard(template_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:confirm_delete:"))
async def do_delete(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    template_id = int(callback.data.split(":")[2])
    t = await session.get(PostcardTemplate, template_id)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return
    await session.delete(t)
    await session.flush()
    await callback.message.edit_text(
        "🗑 Шаблон удалён.", reply_markup=admin_main_keyboard()
    )
    await callback.answer("Удалено")


# ============ Создание с динамическими категориями ============

@router.callback_query(F.data == "admin:add_template")
async def start_add_template(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    result = await session.execute(
        select(MenuSection)
        .where(MenuSection.is_active.is_(True))
        .order_by(MenuSection.sort_order, MenuSection.id)
    )
    sections = result.scalars().all()

    if not sections:
        await callback.answer(
            "⚠️ Сначала создайте категорию в «📁 Категории меню»",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        "📋 <b>Шаг 1/4.</b> Выберите категорию для новой открытки:",
        reply_markup=categories_for_new_keyboard(sections),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:new_occasion:"))
async def new_template_occasion(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":")[2]
    section = (await session.execute(
        select(MenuSection).where(MenuSection.code == occasion)
    )).scalar_one_or_none()
    if section is None:
        await callback.answer("Категория не найдена", show_alert=True)
        return

    await state.update_data(new_occasion=occasion)
    await state.set_state(AdminStates.new_template_title)
    await callback.message.edit_text(
        f"<b>Шаг 2/4.</b> Категория: {section.title}\n\n"
        "Введите <b>название</b> открытки (до 128 символов):\n"
        "Пример: «Романтичный вечер»",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.new_template_title)
async def new_template_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ Название от 1 до 128 символов:")
        return
    await state.update_data(new_title=title)
    await state.set_state(AdminStates.new_template_description)
    await message.answer(
        "<b>Шаг 3/4.</b> Введите описание (до 500 символов):",
        reply_markup=template_cancel_keyboard(),
    )


@router.message(AdminStates.new_template_description)
async def new_template_description(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    desc = (message.text or "").strip()
    if not desc or len(desc) > 500:
        await message.answer("❌ Описание от 1 до 500 символов:")
        return
    await state.update_data(new_description=desc)
    await state.set_state(AdminStates.new_template_price)
    await message.answer(
        "<b>Шаг 4/4.</b> Введите цену в рублях (целое число):",
        reply_markup=template_cancel_keyboard(),
    )


@router.message(AdminStates.new_template_price)
async def new_template_price(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return
    try:
        price = Decimal(message.text.strip())
        if price <= 0 or price > 100000:
            raise InvalidOperation
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("❌ Введите целое число от 1 до 100000:")
        return

    data = await state.get_data()
    occasion = data["new_occasion"]
    title = data["new_title"]

    from sqlalchemy import func
    n = (await session.execute(
        select(func.count()).select_from(PostcardTemplate)
    )).scalar_one() + 1
    code = f"{occasion}_custom_{n}"

    t = PostcardTemplate(
        code=code,
        occasion=occasion,
        title=title,
        description=data["new_description"],
        price=price,
        html_template="interactive.html",
        is_active=True,
    )
    session.add(t)
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ <b>Шаблон создан!</b>\n\n"
        f"<b>{title}</b>\n"
        f"Код: <code>{code}</code>\n"
        f"Категория: {occasion}\n"
        f"Цена: {int(price)} ₽\n\n"
        "Он сразу в каталоге. HTML по умолчанию — "
        "<code>interactive.html</code>.\n"
        "Заменить HTML/meta можно в карточке шаблона.",
        reply_markup=admin_main_keyboard(),
    )


# ============ Редактирование полей ============

@router.callback_query(F.data.startswith("tpl_edit_title:"))
async def edit_title(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.edit_template_title)
    await callback.message.edit_text(
        "✏️ Введите новое название:",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.edit_template_title)
async def save_title(message: Message, state: FSMContext, session: AsyncSession):
    if not is_admin(message.from_user.id):
        return
    title = (message.text or "").strip()
    if not title or len(title) > 128:
        await message.answer("❌ От 1 до 128 символов:")
        return
    data = await state.get_data()
    t = await session.get(PostcardTemplate, data.get("_edit_tid"))
    if t is None:
        await message.answer("❌ Шаблон не найден")
        await state.set_state(AdminStates.in_panel)
        return
    t.title = title
    await session.flush()
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ Название: <b>{title}</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("tpl_edit_desc:"))
async def edit_desc(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.edit_template_description)
    await callback.message.edit_text(
        "📝 Введите новое описание (до 500 символов):",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.edit_template_description)
async def save_desc(message: Message, state: FSMContext, session: AsyncSession):
    if not is_admin(message.from_user.id):
        return
    desc = (message.text or "").strip()
    if not desc or len(desc) > 500:
        await message.answer("❌ От 1 до 500 символов:")
        return
    data = await state.get_data()
    t = await session.get(PostcardTemplate, data.get("_edit_tid"))
    if t is None:
        await message.answer("❌ Шаблон не найден")
        await state.set_state(AdminStates.in_panel)
        return
    t.description = desc
    await session.flush()
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        "✅ Описание обновлено",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("tpl_edit_price:"))
async def edit_price(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.edit_template_price)
    await callback.message.edit_text(
        "💰 Введите новую цену в рублях (целое число):",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.edit_template_price)
async def save_price(message: Message, state: FSMContext, session: AsyncSession):
    if not is_admin(message.from_user.id):
        return
    try:
        price = Decimal(message.text.strip())
        if price <= 0 or price > 100000:
            raise InvalidOperation
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("❌ Введите целое число от 1 до 100000:")
        return
    data = await state.get_data()
    t = await session.get(PostcardTemplate, data.get("_edit_tid"))
    if t is None:
        await message.answer("❌ Шаблон не найден")
        await state.set_state(AdminStates.in_panel)
        return
    t.price = price
    await session.flush()
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ Цена: <b>{int(price)} ₽</b>",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("tpl_edit_category:"))
async def edit_category(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)

    result = await session.execute(
        select(MenuSection)
        .where(MenuSection.is_active.is_(True))
        .order_by(MenuSection.sort_order, MenuSection.id)
    )
    sections = result.scalars().all()
    await callback.message.edit_text(
        "📁 Выберите новую категорию для шаблона:",
        reply_markup=categories_choice_keyboard(sections),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_set_category:"))
async def set_category(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    code = callback.data.split(":", 1)[1]
    data = await state.get_data()
    t = await session.get(PostcardTemplate, data.get("_edit_tid"))
    if t is None:
        await callback.answer("Шаблон не найден", show_alert=True)
        return
    section = (await session.execute(
        select(MenuSection).where(MenuSection.code == code)
    )).scalar_one_or_none()
    if section is None:
        await callback.answer("Категория не найдена", show_alert=True)
        return
    t.occasion = code
    await session.flush()
    await state.set_state(AdminStates.in_panel)
    await callback.message.edit_text(
        f"✅ Категория: <b>{section.title}</b>",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


# ============ HTML-файл ============

@router.callback_query(F.data.startswith("tpl_edit_html:"))
async def edit_html(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    files = sorted([p.name for p in POSTCARDS_DIR.glob("*.html")])
    if not files:
        await callback.answer(
            "⚠️ Нет HTML-файлов в templates/postcards/", show_alert=True
        )
        return

    await callback.message.edit_text(
        f"📄 <b>HTML для «{t.title}»</b>\n\n"
        f"Текущий: <code>{t.html_template}</code>\n\n"
        "Выберите из существующих или загрузите свой:",
        reply_markup=html_files_keyboard(tid, files),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_set_html:"))
async def set_html(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    parts = callback.data.split(":", 2)
    tid = int(parts[1])
    filename = parts[2]

    full_path = POSTCARDS_DIR / filename
    if not full_path.exists():
        await callback.answer("Файл не найден", show_alert=True)
        return

    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Шаблон не найден", show_alert=True)
        return
    t.html_template = filename
    await session.flush()
    await callback.message.edit_text(
        f"✅ HTML обновлён: <code>{filename}</code>",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("OK")


@router.callback_query(F.data.startswith("tpl_upload_html:"))
async def upload_html_prompt(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.upload_template_html)
    await callback.message.edit_text(
        "📤 <b>Загрузка HTML</b>\n\n"
        "Отправьте <b>.html</b> файл (до 5 МБ).\n\n"
        "В файле можно использовать Jinja2-переменные:\n"
        "<code>{{ recipient_name }}</code>, "
        "<code>{{ main_text }}</code>, "
        "<code>{{ signature }}</code>, "
        "<code>{{ card_url }}</code>\n\n"
        "После загрузки файл появится в templates/postcards/ "
        "и станет доступен в списке.",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.upload_template_html, F.document)
async def upload_html_receive(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".html"):
        await message.answer("❌ Нужен файл с расширением .html")
        return
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        await message.answer("❌ Файл больше 5 МБ")
        return

    data = await state.get_data()
    tid = data.get("_edit_tid")

    try:
        bot_file = await message.bot.get_file(doc.file_id)
        file_bytes = await message.bot.download_file(bot_file.file_path)
    except Exception as e:
        log.exception("Ошибка скачивания HTML: %s", e)
        await message.answer("❌ Не удалось скачать файл")
        return

    # Уникальное имя, чтобы не перезаписать
    import uuid
    base = Path(doc.file_name).stem
    safe = "".join(c for c in base if c.isalnum() or c in "_-")[:32]
    if not safe:
        safe = "custom"
    filename = f"{safe}_{uuid.uuid4().hex[:6]}.html"

    POSTCARDS_DIR.mkdir(parents=True, exist_ok=True)
    target = POSTCARDS_DIR / filename
    target.write_bytes(file_bytes.read())

    if tid:
        t = await session.get(PostcardTemplate, tid)
        if t:
            t.html_template = filename
            await session.flush()

    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ <b>HTML загружен!</b>\n\n"
        f"Файл: <code>{filename}</code>\n"
        + (f"Привязан к шаблону." if tid else ""),
        reply_markup=admin_main_keyboard(),
    )


# ============ Meta JSON ============

@router.callback_query(F.data.startswith("tpl_edit_meta:"))
async def edit_meta(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    preview = "— пусто —"
    if t.meta_json:
        try:
            text = json.dumps(t.meta_json, ensure_ascii=False, indent=2)
            preview = text[:600] + ("…" if len(text) > 600 else "")
        except Exception:
            preview = "— ошибка сериализации —"

    await callback.message.edit_text(
        f"🎨 <b>Meta JSON для «{t.title}»</b>\n\n"
        f"Текущий:\n<pre>{preview}</pre>\n\n"
        "Загрузите <code>.json</code> или очистите.",
        reply_markup=meta_json_keyboard(tid),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_upload_meta:"))
async def upload_meta_prompt(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.upload_template_meta)
    await callback.message.edit_text(
        "📤 <b>Загрузка meta.json</b>\n\n"
        "Отправьте <b>.json</b> файл. Пример структуры:\n\n"
        "<pre>{\n"
        '  "q1": "у меня к тебе вопрос…",\n'
        '  "lead": "Открывай скорее",\n'
        '  "q2": "Куда пойдём?",\n'
        '  "choices": [\n'
        '    {"icon": "🎬", "name": "Кино"},\n'
        '    {"icon": "☕", "name": "Кафе"}\n'
        "  ]\n"
        "}</pre>",
        reply_markup=template_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.upload_template_meta, F.document)
async def upload_meta_receive(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".json"):
        await message.answer("❌ Нужен файл с расширением .json")
        return
    if doc.file_size and doc.file_size > 1024 * 1024:
        await message.answer("❌ Файл больше 1 МБ")
        return

    data = await state.get_data()
    tid = data.get("_edit_tid")

    try:
        bot_file = await message.bot.get_file(doc.file_id)
        file_bytes = await message.bot.download_file(bot_file.file_path)
        content = file_bytes.read().decode("utf-8")
        meta = json.loads(content)
    except json.JSONDecodeError as e:
        await message.answer(f"❌ Невалидный JSON: {e}")
        return
    except Exception as e:
        log.exception("Ошибка чтения meta: %s", e)
        await message.answer("❌ Не удалось прочитать файл")
        return

    if not isinstance(meta, dict):
        await message.answer("❌ JSON должен быть объектом (словарём)")
        return

    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await message.answer("❌ Шаблон не найден")
        await state.set_state(AdminStates.in_panel)
        return

    t.meta_json = meta
    await session.flush()
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ <b>Meta обновлён!</b>\n\n"
        f"Ключей: {len(meta)}\n"
        "Шаблон теперь использует свою meta вместо стандартной.",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("tpl_clear_meta:"))
async def clear_meta(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    tid = int(callback.data.split(":")[1])
    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return
    t.meta_json = None
    await session.flush()
    await callback.message.edit_text(
        "🗑 Meta очищена. Шаблон использует стандартную конфигурацию.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Очищено")


# ============ Массовые действия ============

@router.callback_query(F.data == "admin:bulk_actions")
async def show_bulk_actions(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import func as _f
    total = (await session.execute(
        select(_f.count()).select_from(PostcardTemplate)
    )).scalar_one()
    active = (await session.execute(
        select(_f.count()).select_from(PostcardTemplate)
        .where(PostcardTemplate.is_active.is_(True))
    )).scalar_one()
    hidden = total - active

    text = (
        "🔧 <b>Массовые действия с шаблонами</b>\n\n"
        f"Всего шаблонов: <b>{total}</b>\n"
        f"✅ Активных: <b>{active}</b>\n"
        f"⏸ Скрытых: <b>{hidden}</b>\n\n"
        "⚠️ <b>Аварийный режим</b> — «⏸ Скрыть все»: ни одна "
        "открытка не будет доступна для покупки. Старые ссылки "
        "и заказы продолжат работать.\n\n"
        "Полезно, если HTML сломался или платёжка упала."
    )
    await callback.message.edit_text(
        text,
        reply_markup=bulk_actions_keyboard(active, hidden, total),
    )
    await callback.answer()


@router.callback_query(F.data == "bulk:hide_all")
async def confirm_hide_all(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    await callback.message.edit_text(
        "🚨 <b>Скрыть ВСЕ шаблоны?</b>\n\n"
        "Каталог станет пустым. Новые заказы создать будет нельзя.\n\n"
        "Старые открытки и ссылки продолжат работать.\n"
        "Когда проблема решится — включите обратно.",
        reply_markup=confirm_bulk_hide_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "bulk:hide_all_confirm")
async def do_hide_all(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import update as _update
    await session.execute(
        _update(PostcardTemplate).values(is_active=False)
    )
    await session.flush()

    await callback.message.edit_text(
        "🚨 <b>Все шаблоны скрыты.</b>\n\n"
        "Каталог пуст. Чтобы вернуть — «🔧 Массовые действия» → "
        "«✅ Показать все».",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Скрыто")


@router.callback_query(F.data == "bulk:show_all")
async def confirm_show_all(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return
    await callback.message.edit_text(
        "✅ <b>Показать ВСЕ шаблоны?</b>\n\n"
        "Все ранее скрытые открытки снова станут доступны для покупки.",
        reply_markup=confirm_bulk_show_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "bulk:show_all_confirm")
async def do_show_all(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    from sqlalchemy import update as _update
    await session.execute(
        _update(PostcardTemplate).values(is_active=True)
    )
    await session.flush()

    await callback.message.edit_text(
        "✅ <b>Все шаблоны активированы.</b>",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Активировано")


@router.callback_query(F.data == "bulk:reload_html")
async def reload_html(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    if not POSTCARDS_DIR.exists():
        await callback.answer("Папка не найдена", show_alert=True)
        return

    files = [p.name for p in POSTCARDS_DIR.glob("*.html")]
    # Ничего не сохраняем — Jinja2 и так читает с диска свежие файлы.
    # Просто покажем, что есть.
    await callback.message.edit_text(
        f"🔄 <b>HTML из папки</b>\n\n"
        f"Найдено файлов: <b>{len(files)}</b>\n\n"
        + "\n".join(f"• <code>{f}</code>" for f in sorted(files)[:30])
        + (f"\n\n<i>и ещё {len(files) - 30}…</i>"
           if len(files) > 30 else "")
        + "\n\n<i>Jinja2 читает файлы с диска при каждом рендере — "
          "перечитывать вручную не нужно.</i>",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


# ============ Скрыть все шаблоны в категории ============

@router.callback_query(F.data.startswith("admin:section_hide_templates:"))
async def hide_section_templates(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    sec_id = int(callback.data.split(":")[2])
    s = await session.get(MenuSection, sec_id)
    if s is None:
        await callback.answer("Не найдена", show_alert=True)
        return

    from sqlalchemy import update as _update
    result = await session.execute(
        _update(PostcardTemplate)
        .where(PostcardTemplate.occasion == s.code)
        .values(is_active=False)
    )
    await session.flush()

    await callback.message.edit_text(
        f"⏸ <b>Все шаблоны категории «{s.title}» скрыты.</b>\n\n"
        "Вернуть можно через «📋 Список открыток» или "
        "«🔧 Массовые действия».",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Скрыто")


# ============ Превью-картинка для шаблона ============

PREVIEWS_DIR = Path("static/previews")


@router.callback_query(F.data.startswith("tpl_preview:"))
async def manage_preview(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    tid = int(callback.data.split(":")[1])
    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    current = "— нет —"
    if t.preview_url:
        current = t.preview_url.split("/")[-1]

    await state.update_data(_edit_tid=tid)
    await state.set_state(AdminStates.upload_preview)

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🗑 Удалить превью",
            callback_data=f"tpl_preview_delete:{tid}",
        )],
        [InlineKeyboardButton(
            text="← Назад", callback_data=f"admin:edit_template:{tid}"
        )],
    ])

    await callback.message.edit_text(
        f"🖼 <b>Превью для «{t.title}»</b>\n\n"
        f"Текущее: <code>{current}</code>\n\n"
        "Отправьте фото (JPG/PNG, до 5 МБ).\n"
        "Оно появится в карточке шаблона как обложка.",
        reply_markup=kb,
    )
    await callback.answer()


@router.message(AdminStates.upload_preview, F.photo)
async def receive_preview(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    photo = message.photo[-1]  # последнее = максимальное разрешение
    if photo.file_size and photo.file_size > 5 * 1024 * 1024:
        await message.answer("❌ Файл больше 5 МБ")
        return

    data = await state.get_data()
    tid = data.get("_edit_tid")

    try:
        bf = await message.bot.get_file(photo.file_id)
        fb = await message.bot.download_file(bf.file_path)
    except Exception:
        await message.answer("❌ Не удалось скачать фото")
        return

    import uuid as _uuid
    filename = f"preview_{_uuid.uuid4().hex[:12]}.jpg"
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    (PREVIEWS_DIR / filename).write_bytes(fb.read())

    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await message.answer("❌ Шаблон не найден")
        await state.set_state(AdminStates.in_panel)
        return

    # Удаляем старое превью, если было
    if t.preview_url:
        old_name = t.preview_url.split("/")[-1]
        old_file = PREVIEWS_DIR / old_name
        if old_file.exists():
            try:
                old_file.unlink()
            except Exception:
                pass

    t.preview_url = f"/static/previews/{filename}"
    await session.flush()

    await state.set_state(AdminStates.in_panel)
    await message.answer(
        f"✅ <b>Превью загружено!</b>\n\n"
        f"Файл: <code>{filename}</code>\n"
        "Теперь оно показывается в карточке шаблона.",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("tpl_preview_delete:"))
async def delete_preview(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    tid = int(callback.data.split(":")[1])
    t = await session.get(PostcardTemplate, tid)
    if t is None:
        await callback.answer("Не найден", show_alert=True)
        return

    if t.preview_url:
        old_name = t.preview_url.split("/")[-1]
        old_file = PREVIEWS_DIR / old_name
        if old_file.exists():
            try:
                old_file.unlink()
            except Exception:
                pass

    t.preview_url = None
    await session.flush()

    await callback.message.edit_text(
        "🗑 Превью удалено.",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer("Удалено")
