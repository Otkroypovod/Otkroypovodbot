from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.bot.keyboards.documents import (
    document_back_keyboard,
    documents_main_keyboard,
)
from app.legal.documents import chunk_text, get_document, get_document_title

router = Router(name="documents")


@router.callback_query(F.data == "menu:documents")
async def show_documents_menu(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "📄 <b>Документы</b>\n\n"
        "Здесь вы можете ознакомиться с юридическими документами:\n\n"
        "• <b>Политика конфиденциальности</b> — как мы обрабатываем "
        "ваши персональные данные (152-ФЗ).\n"
        "• <b>Публичная оферта</b> — условия оказания услуг, "
        "оплата, возврат.",
        reply_markup=documents_main_keyboard(),
    )


@router.callback_query(F.data.startswith("doc:show:"))
async def show_document(callback: CallbackQuery):
    doc_type = callback.data.split(":")[2]
    text = get_document(doc_type)
    if text is None:
        await callback.answer("Документ не найден", show_alert=True)
        return

    await callback.answer()

    # Отправляем по частям (если длинный)
    parts = chunk_text(text, limit=3500)
    total = len(parts)

    for i, part in enumerate(parts, 1):
        prefix = f"<i>(часть {i}/{total})</i>\n\n" if total > 1 else ""
        # Кнопки только в последнем сообщении
        if i == total:
            await callback.message.answer(
                prefix + part,
                reply_markup=document_back_keyboard(),
            )
        else:
            await callback.message.answer(prefix + part)
