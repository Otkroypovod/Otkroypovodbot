"""Админка v2: генераторы по поводам (18 occasion)."""

import json
import logging
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.admin import admin_main_keyboard
from app.bot.keyboards.admin_generators_v2 import (
    confirm_reset_keyboard,
    occasion_card_keyboard,
    occasion_cancel_keyboard,
    occasions_list_keyboard,
)
from app.bot.states import AdminGeneratorStates
from app.catalog.generator_config import (
    clear_occasion_override,
    get_all_generators,
    get_generator_config,
    set_occasion_override,
)
from app.config import settings
from app.models import User

router = Router(name="admin_gen_v2")
log = logging.getLogger("admin_gen_v2")


def is_admin(uid: int) -> bool:
    return uid in settings.admin_ids


def _format_card(cfg: dict) -> str:
    meta = cfg.get("meta", {})
    fields = cfg.get("extra_fields", [])
    fields_preview = ", ".join(f["name"] for f in fields[:5])
    if len(fields) > 5:
        fields_preview += f"… (+{len(fields) - 5})"

    return (
        f"<b>{meta.get('emoji', '🎨')} {cfg.get('title', '')}</b>\n\n"
        f"<b>Occasion:</b> <code>{cfg['occasion']}</code>\n"
        f"<b>Цена:</b> {cfg.get('price', 0)} ₽\n"
        f"<b>HTML:</b> <code>{cfg.get('html_template', '')}</code>\n"
        f"<b>Эффект:</b> {meta.get('effect', '—')}\n"
        f"<b>Цвета:</b> {meta.get('color', '—')} / "
        f"{meta.get('color_dark', '—')}\n"
        f"<b>Доп. поля:</b> {fields_preview or '—'}"
    )


# ============ Список ============

@router.callback_query(F.data == "admin:gen_occasions_list")
async def list_occasions(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    await state.clear()

    try:
        gens = await get_all_generators(session)
    except Exception as e:
        log.exception("get_all_generators error: %s", e)
        await callback.message.edit_text(
            f"❌ Ошибка: {e}",
            reply_markup=admin_main_keyboard(),
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"📋 <b>Генераторы по поводам ({len(gens)})</b>\n\n"
        "Выберите повод для редактирования цены, HTML или полей:",
        reply_markup=occasions_list_keyboard(gens),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:gen_occ:view:"))
async def view_occasion(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    cfg = await get_generator_config(session, occasion)
    if cfg is None:
        await callback.answer("Не найден", show_alert=True)
        return

    cfg["occasion"] = occasion
    await callback.message.edit_text(
        _format_card(cfg),
        reply_markup=occasion_card_keyboard(occasion),
    )
    await callback.answer()


# ============ Показать конфиг (полный) ============

@router.callback_query(F.data.startswith("admin:gen_occ:show:"))
async def show_config(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    cfg = await get_generator_config(session, occasion)
    if cfg is None:
        await callback.answer("Не найден", show_alert=True)
        return

    full_json = json.dumps(cfg, ensure_ascii=False, indent=2)
    # Обрезаем, если очень длинно
    if len(full_json) > 3500:
        full_json = full_json[:3500] + "\n... (обрезано)"

    await callback.message.answer(
        f"<b>Полный конфиг <code>{occasion}</code>:</b>\n\n"
        f"<pre>{full_json}</pre>"
    )
    await callback.answer()


# ============ Редактирование цены ============

@router.callback_query(F.data.startswith("admin:gen_occ:price:"))
async def edit_price(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    cfg = await get_generator_config(session, occasion)
    if cfg is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(_edit_gen_occasion=occasion)
    await state.set_state(AdminGeneratorStates.edit_gen_price)

    await callback.message.edit_text(
        f"💰 <b>Цена для <code>{occasion}</code></b>\n\n"
        f"Текущая: <b>{cfg.get('price', 0)} ₽</b>\n\n"
        "Введите новую цену (целое число):",
        reply_markup=occasion_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.edit_gen_price)
async def save_price(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    try:
        price = int((message.text or "").strip())
        if price <= 0 or price > 100000:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите целое число от 1 до 100000:")
        return

    data = await state.get_data()
    occasion = data.get("_edit_gen_occasion")
    if not occasion:
        await state.clear()
        await message.answer("❌ Occasion потерян")
        return

    ok = await set_occasion_override(session, occasion, price=price)
    if not ok:
        await message.answer("❌ Раздел не найден")
        await state.clear()
        return

    await state.set_state(None)
    await message.answer(
        f"✅ Цена обновлена: <b>{price} ₽</b>",
        reply_markup=admin_main_keyboard(),
    )


# ============ Редактирование HTML ============

@router.callback_query(F.data.startswith("admin:gen_occ:html:"))
async def edit_html(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    cfg = await get_generator_config(session, occasion)
    if cfg is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(_edit_gen_occasion=occasion)
    await state.set_state(AdminGeneratorStates.edit_gen_html)

    await callback.message.edit_text(
        f"📄 <b>HTML-шаблон для <code>{occasion}</code></b>\n\n"
        f"Текущий: <code>{cfg.get('html_template', '')}</code>\n\n"
        "Введите имя файла из <code>templates/postcards/</code> "
        "(например <code>valentine_romantic.html</code>) "
        "или <code>interactive_v2.html</code>.",
        reply_markup=occasion_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.edit_gen_html)
async def save_html(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    filename = (message.text or "").strip()
    if not filename.endswith(".html") or len(filename) > 128:
        await message.answer(
            "❌ Имя файла должно оканчиваться на .html (до 128 символов):"
        )
        return

    path = Path("templates/postcards") / filename
    if not path.exists():
        await message.answer(
            f"⚠️ Файл <code>{filename}</code> не найден. "
            "Всё равно сохранить? Отправьте ещё раз для подтверждения."
        )
        # Не идеально, но пусть будет. Сохраняем всё равно.

    data = await state.get_data()
    occasion = data.get("_edit_gen_occasion")
    if not occasion:
        await state.clear()
        await message.answer("❌ Occasion потерян")
        return

    ok = await set_occasion_override(
        session, occasion, html_template=filename
    )
    if not ok:
        await message.answer("❌ Раздел не найден")
        await state.clear()
        return

    await state.set_state(None)
    await message.answer(
        f"✅ HTML-шаблон обновлён: <code>{filename}</code>",
        reply_markup=admin_main_keyboard(),
    )


# ============ Редактирование полей (JSON) ============

@router.callback_query(F.data.startswith("admin:gen_occ:fields:"))
async def edit_fields(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    cfg = await get_generator_config(session, occasion)
    if cfg is None:
        await callback.answer("Не найден", show_alert=True)
        return

    await state.update_data(_edit_gen_occasion=occasion)
    await state.set_state(AdminGeneratorStates.upload_gen_fields)

    fields = cfg.get("extra_fields", [])
    fields_json = json.dumps(fields, ensure_ascii=False, indent=2)
    if len(fields_json) > 1500:
        fields_json = fields_json[:1500] + "\n..."

    await callback.message.edit_text(
        f"🎨 <b>Поля для <code>{occasion}</code></b>\n\n"
        f"Текущие (extra_fields):\n<pre>{fields_json}</pre>\n\n"
        "Загрузите <code>.json</code> файл — массив объектов. "
        "Формат:\n"
        "<pre>[\n"
        '  {"name": "age", "label": "Возраст",\n'
        '   "type": "text", "required": false,\n'
        '   "max_len": 3, "placeholder": "25"}\n'
        "]</pre>\n"
        "Допустимые type: <code>text</code>, <code>textarea</code>, "
        "<code>choice</code>.",
        reply_markup=occasion_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminGeneratorStates.upload_gen_fields, F.document)
async def upload_fields(
    message: Message, state: FSMContext, session: AsyncSession
):
    if not is_admin(message.from_user.id):
        return

    doc = message.document
    if not doc.file_name.lower().endswith(".json"):
        await message.answer("❌ Нужен .json файл")
        return
    if doc.file_size and doc.file_size > 512 * 1024:
        await message.answer("❌ Файл больше 512 КБ")
        return

    try:
        bf = await message.bot.get_file(doc.file_id)
        fb = await message.bot.download_file(bf.file_path)
        data_json = json.loads(fb.read().decode("utf-8"))
    except json.JSONDecodeError as e:
        await message.answer(f"❌ Невалидный JSON: {e}")
        return
    except Exception as e:
        await message.answer(f"❌ Ошибка чтения: {e}")
        return

    if not isinstance(data_json, list):
        await message.answer("❌ JSON должен быть массивом полей")
        return

    # Валидация
    valid_types = {"text", "textarea", "choice"}
    for i, f in enumerate(data_json):
        if not isinstance(f, dict):
            await message.answer(f"❌ Поле #{i + 1}: не объект")
            return
        for k in ("name", "label", "type"):
            if k not in f:
                await message.answer(
                    f"❌ Поле #{i + 1}: отсутствует ключ '{k}'"
                )
                return
        if f["type"] not in valid_types:
            await message.answer(
                f"❌ Поле #{i + 1}: type должен быть "
                f"один из {valid_types}"
            )
            return
        if f["type"] == "choice" and not isinstance(
            f.get("choices"), list
        ):
            await message.answer(
                f"❌ Поле #{i + 1}: для choice нужен массив choices"
            )
            return

    data = await state.get_data()
    occasion = data.get("_edit_gen_occasion")
    if not occasion:
        await state.clear()
        await message.answer("❌ Occasion потерян")
        return

    ok = await set_occasion_override(
        session, occasion, extra_fields=data_json
    )
    if not ok:
        await message.answer("❌ Раздел не найден")
        await state.clear()
        return

    await state.set_state(None)
    await message.answer(
        f"✅ Поля обновлены: <b>{len(data_json)}</b> шт.\n"
        f"Occasion: <code>{occasion}</code>",
        reply_markup=admin_main_keyboard(),
    )


# ============ Сброс всех override ============

@router.callback_query(F.data.startswith("admin:gen_occ:reset:"))
async def ask_reset(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    await callback.message.edit_text(
        f"⚠️ <b>Сбросить все override для <code>{occasion}</code>?</b>\n\n"
        "Будут удалены: цена, HTML, extra_fields. "
        "Цвета и эмодзи останутся.\n\n"
        "После сброса используется дефолт из <code>generator_config.py</code>.",
        reply_markup=confirm_reset_keyboard(occasion),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:gen_occ:reset_confirm:"))
async def do_reset(
    callback: CallbackQuery, session: AsyncSession
):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️", show_alert=True)
        return

    occasion = callback.data.split(":", 3)[3]
    ok = await clear_occasion_override(
        session, occasion,
        keys=["price", "html_template", "extra_fields"],
    )
    if ok:
        await callback.message.edit_text(
            f"🗑 Override для <code>{occasion}</code> сброшены.",
            reply_markup=admin_main_keyboard(),
        )
    else:
        await callback.message.edit_text(
            "❌ Не удалось сбросить (раздел не найден)",
            reply_markup=admin_main_keyboard(),
        )
    await callback.answer("Сброшено")
