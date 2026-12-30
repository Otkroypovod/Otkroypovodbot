from decimal import Decimal
from app.bot.keyboards.promo import (
    promo_apply_in_preview_keyboard,
    promo_in_preview_active_keyboard,
)
from app.services.promo import apply_discount, validate_promo, PromoError
from app.models import PromoCode
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.promo import promo_enter_keyboard
from app.bot.states import PromoStates
from app.bot.keyboards.catalog import (
    get_main_menu_keyboard,
    cancel_keyboard,
    main_menu_keyboard,
    preview_keyboard,
)
from app.bot.keyboards.order import subscription_use_keyboard,  choice_keyboard, multi_keyboard
from app.bot.states import OrderStates
from app.catalog.scenarios import get_scenario
from app.models import Order, PostcardTemplate, User
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.config import settings
router = Router(name="order")


# ===== Вспомогательные функции =====

async def _ask_field(state: FSMContext, field: dict, idx: int):
    """Показывает очередной вопрос и клавиатуру под его тип."""
    data = await state.get_data()
    label = f"{idx + 1}️⃣ {field['label']}"

    if field["type"] == "choice":
        text = label + "\n\nВыберите один вариант:"
        kb = choice_keyboard(idx, field["choices"])
    elif field["type"] == "multi":
        selected = set(data.get(f"_multi_{field['name']}", []))
        text = label + "\n\n(можно выбрать несколько, потом «Готово»)"
        kb = multi_keyboard(idx, field["choices"], selected)
    else:
        text = label
        # Для main_text / confession — показываем «💡 Готовые фразы»
        if field["name"] in ("main_text", "confession"):
            kb = suggest_button_keyboard()
        else:
            kb = cancel_keyboard()

    return text, kb


async def _advance(
    target, state: FSMContext, session: AsyncSession
):
    """Переходит к следующему полю или к предпросмотру.

    target — либо Message, либо CallbackQuery.
    """
    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))
    idx = data.get("field_idx", 0)

    if idx >= len(scenario):
        await show_preview(target, state)
        return

    field = scenario[idx]
    text, kb = await _ask_field(state, field, idx)

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


async def show_preview(target, state: FSMContext, session):
    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))

    base_price = int(data.get("template_price", 0))
    # Проверяем, применим ли промокод к этому шаблону
    _promo_warning = False
    if data.get("pending_promo_code"):
        from app.models import PromoCode as _PC, PostcardTemplate as _PT
        from sqlalchemy import select as _sel
        from app.services.promo import is_promo_applicable
        _r = await session.execute(_sel(_PC).where(
            _PC.code == data["pending_promo_code"]))
        _promo = _r.scalar_one_or_none()
        _occ = data.get("template_occasion")
        if _promo and not is_promo_applicable(
            _promo, template_id=data.get("template_id"), occasion=_occ
        ):
            _promo_warning = True
    promo_code = data.get("pending_promo_code")
    discount = int(data.get("pending_discount_percent", 0))
    template_id = data.get("template_id")
    _promo_invalid_for_template = False
    if promo_code:
        from app.models import PromoCode as _PC
        from sqlalchemy import select as _sel
        _r = await None if False else None  # placeholder
    final_price = apply_discount(base_price, discount) if promo_code else base_price

    lines = ["<b>Предпросмотр открытки</b>", ""]
    lines.append(f"<b>Шаблон:</b> {data.get('template_title', '')}")
    for f in scenario:
        val = data.get(f["name"], "")
        if isinstance(val, list):
            val = ", ".join(val) if val else "—"
        elif not val:
            val = "—"
        lines.append(f"<b>{f['label']}:</b> {val}")
    lines.append("")
    # Апселл: если пользователь ещё не купил пакет
    show_upsell = False
    try:
        from app.config import settings as _s
        from app.models import Subscription as _Sub
        from sqlalchemy import select as _sel
        from app.models import User as _User
        _uid = data.get("_user_id")
        if _s.upsell_enabled and _uid:
            _has_pack = (await session.execute(
                _sel(_Sub).where(_Sub.user_id == _uid).limit(1)
            )).scalar_one_or_none()
            # Показываем только если НЕ покупал пакет
            show_upsell = _has_pack is None
    except Exception:
        show_upsell = False

    if promo_code and final_price == 0:
        lines.append(
            f"💰 К оплате: <b>🎁 Бесплатно</b> "
            f"<s>{base_price} ₽</s> "
            f"<i>(промокод {promo_code}, −100%)</i>"
        )
    elif promo_code and final_price != base_price:
        lines.append(
            f"💰 К оплате: <b>{final_price} ₽</b> "
            f"<s>{base_price} ₽</s> "
            f"<i>(промокод {promo_code}, −{discount}%)</i>"
        )
    else:
        lines.append(f"💰 К оплате: <b>{base_price} ₽</b>")
    if _promo_warning:
        lines.append("")
        lines.append(
            "⚠️ <b>Промокод не действует на эту открытку.</b> "
            "Скидка не применится. Можно убрать его кнопкой ниже."
        )
    if show_upsell:
        lines.append("")
        lines.append("💡 <b>Совет:</b> пакет открыток дешевле на 20%. "
                     "Купите — и спишите одну прямо сейчас.")

    text = "\n".join(lines)
    await state.set_state(OrderStates.preview)

    # Клавиатура: если промокод уже есть — «Убрать», иначе — «Применить»
    from app.bot.keyboards.catalog import preview_keyboard
    base_kb = preview_keyboard().inline_keyboard

    if promo_code:
        extra = promo_in_preview_active_keyboard().inline_keyboard
    else:
        extra = promo_apply_in_preview_keyboard().inline_keyboard

    from aiogram.types import InlineKeyboardMarkup
    merged = InlineKeyboardMarkup(inline_keyboard=list(base_kb) + list(extra))

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=merged)
    else:
        await target.answer(text, reply_markup=merged)

# ===== Старт заказа =====

@router.callback_query(F.data.startswith("template:start:"))
async def start_order(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    template_id = int(callback.data.split(":")[2])
    template = await session.get(PostcardTemplate, template_id)
    if template is None:
        await callback.answer("Шаблон не найден", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        template_id=template.id,
        template_title=template.title,
        template_occasion=template.occasion,
        template_price=int(template.price),
        field_idx=0,
        _user_id=user.id,
    )
    await state.set_state(OrderStates.filling)

    await callback.message.edit_text(
        f"Отлично! Оформляем «{template.title}»."
    )
    await _advance(callback, state, session)
    await callback.answer()


# ===== Обработка текстовых полей =====

@router.message(OrderStates.filling)
async def process_text_field(
    message: Message, state: FSMContext, session: AsyncSession
):
    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))
    idx = data.get("field_idx", 0)

    if idx >= len(scenario):
        return
    field = scenario[idx]

    if field["type"] != "text":
        await message.answer("Пожалуйста, выберите вариант кнопкой выше 👆")
        return

    val = (message.text or "").strip()
    max_len = field.get("max_len", 500)
    if not val or len(val) > max_len:
        await message.answer(f"Введите от 1 до {max_len} символов:")
        return

    await state.update_data(**{field["name"]: val, "field_idx": idx + 1})
    await _advance(message, state, session)


# ===== Обработка кнопочных полей =====

@router.callback_query(F.data.startswith("field_choice:"))
async def process_choice(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    _, idx_s, choice_s = callback.data.split(":")
    idx, choice_i = int(idx_s), int(choice_s)

    data = await state.get_data()
    if data.get("field_idx") != idx:
        await callback.answer("Этот вопрос уже неактуален", show_alert=True)
        return

    scenario = get_scenario(data.get("template_occasion", ""))
    field = scenario[idx]
    value = field["choices"][choice_i]
    await state.update_data(**{field["name"]: value, "field_idx": idx + 1})
    await _advance(callback, state, session)
    await callback.answer()


@router.callback_query(F.data.startswith("field_multi:"))
async def process_multi_toggle(callback: CallbackQuery, state: FSMContext):
    _, idx_s, choice_s = callback.data.split(":")
    idx, choice_i = int(idx_s), int(choice_s)

    data = await state.get_data()
    if data.get("field_idx") != idx:
        await callback.answer("Этот вопрос уже неактуален", show_alert=True)
        return

    scenario = get_scenario(data.get("template_occasion", ""))
    field = scenario[idx]
    key = f"_multi_{field['name']}"
    selected = set(data.get(key, []))

    if choice_i in selected:
        selected.discard(choice_i)
    else:
        selected.add(choice_i)

    await state.update_data(**{key: sorted(selected)})
    await callback.message.edit_reply_markup(
        reply_markup=multi_keyboard(idx, field["choices"], selected)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("field_multi_done:"))
async def process_multi_done(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    idx = int(callback.data.split(":")[1])
    data = await state.get_data()
    if data.get("field_idx") != idx:
        await callback.answer("Этот вопрос уже неактуален", show_alert=True)
        return

    scenario = get_scenario(data.get("template_occasion", ""))
    field = scenario[idx]
    key = f"_multi_{field['name']}"
    selected = data.get(key, [])
    if not selected:
        await callback.answer("Выберите хотя бы один вариант", show_alert=True)
        return

    values = [field["choices"][i] for i in selected]
    await state.update_data(**{field["name"]: values, "field_idx": idx + 1})
    await _advance(callback, state, session)
    await callback.answer()


# ===== Действия на предпросмотре =====

@router.callback_query(F.data == "order:restart", OrderStates.preview)
async def restart_order(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))

    # Сбрасываем только ответы и индекс, служебные данные не трогаем
    reset = {"field_idx": 0}
    for f in scenario:
        reset[f["name"]] = ""
        reset[f"_multi_{f['name']}"] = []
    await state.update_data(**reset)
    await state.set_state(OrderStates.filling)

    await callback.message.edit_text("🔄 Заполняем заново.")
    await _advance(callback, state, session)
    await callback.answer()


@router.callback_query(F.data == "order:cancel")
async def cancel_order(callback: CallbackQuery, state: FSMContext, session):
    await state.clear()
    await state.set_state(OrderStates.choosing_occasion)
    await callback.message.edit_text(
        "❌ Заказ отменён.\n\nВыберите другой повод:",
        reply_markup=await get_main_menu_keyboard(session),
    )
    await callback.answer()


@router.callback_query(F.data == "order:confirm", OrderStates.preview)
async def confirm_order(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    from datetime import datetime, timezone
    from app.config import settings
    from app.models import PromoCode

    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))
    payload = {f["name"]: data.get(f["name"], "") for f in scenario}

    base_price = int(data.get("template_price", 0))
    promo_code = data.get("pending_promo_code")
    discount = int(data.get("pending_discount_percent", 0))
    template_id = data.get("template_id")
    _promo_invalid_for_template = False
    if promo_code:
        from app.models import PromoCode as _PC
        from sqlalchemy import select as _sel
        _r = await None if False else None  # placeholder
    final_price = apply_discount(base_price, discount) if promo_code else base_price

    # Валидируем промокод и инкрементим использований
    if promo_code:
        try:
            promo_obj = await validate_promo(session, promo_code)
            promo_obj.uses += 1
        except PromoError:
            promo_code = None
            discount = 0
            final_price = base_price

    # 100% скидка → сразу статус paid, без Robokassa
    is_free = final_price == 0

    order = Order(
        user_id=user.id,
        template_id=data["template_id"],
        data=payload,
        amount=Decimal(str(final_price)),
        promo_code=promo_code,
        status="paid" if is_free else "pending_payment",
    )
    if is_free:
        order.paid_at = datetime.now(timezone.utc)

    session.add(order)
    await session.flush()

    order.payment_inv_id = order.id
    await session.flush()

    # Реферальная награда (если это первая оплата)
    if is_free or order.status == "paid":
        try:
            from app.services.referral import maybe_reward_referrer
            await maybe_reward_referrer(
                session, user, source="order"
            )
        except Exception:
            import logging
            logging.getLogger("referral").exception(
                "Ошибка награды реферала"
            )

    card_url = f"{settings.web_base_url}/card/{order.public_id}"
    promo_line = (
        f"\n🎟 Промокод: <code>{promo_code}</code> (−{discount}%)"
        if promo_code else ""
    )

    if is_free:
        # Бесплатная открытка — выдаём ссылку сразу
        await callback.message.edit_text(
            "🎁 <b>Бесплатная открытка создана!</b>\n\n"
            f"📋 Номер: <code>{order.public_id[:8]}</code>\n"
            f"🎨 Шаблон: {data.get('template_title', '')}\n"
            f"💰 Сумма: <b>0 ₽</b>{promo_line}\n\n"
            "🔗 <b>Ссылка на открытку:</b>\n"
            f"<code>{card_url}</code>\n\n"
            "Скопируйте ссылку и перешлите получателю.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔗 Открыть", url=card_url)],
                [InlineKeyboardButton(
                    text="📦 Мои заказы", callback_data="menu:orders"
                )],
            ]),
        )
    else:
        # Платный заказ: не выдаём открытку до подтверждения ResultURL.
        from app.payments.robokassa import is_enabled, build_payment_url

        if not is_enabled():
            await callback.message.edit_text(
                "⚠️ <b>Оплата временно недоступна</b>\\n\\n"
                "Настройки Robokassa не заполнены или не подходят "
                "для выбранного режима. Обратитесь к администратору."
            )
            await session.delete(order)
            await session.flush()
            await state.clear()
            await callback.answer("Оплата не настроена", show_alert=True)
            return

        payment_url = build_payment_url(
            order_id=order.id,
            amount=order.amount,
            description=f"Открытка: {data.get('template_title', '')}",
        )
        await callback.message.edit_text(
            "💳 <b>Заказ создан — ожидает оплаты</b>\\n\\n"
            f"📋 Номер: <code>{order.public_id[:8]}</code>\\n"
            f"🎨 Шаблон: {data.get('template_title', '')}\\n"
            f"💰 К оплате: <b>{order.amount:.2f} ₽</b>{promo_line}\\n\\n"
            "Нажмите кнопку ниже для перехода на защищённую страницу "
            "Robokassa. Открытка станет доступна только после "
            "подтверждения платежа.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=f"💳 Оплатить {order.amount:.2f} ₽",
                    url=payment_url,
                )],
                [InlineKeyboardButton(
                    text="📦 Мои заказы", callback_data="menu:orders"
                )],
            ]),
        )

    await state.clear()
    await callback.answer(
        "Бесплатная открытка создана" if is_free else "Заказ создан"
    )

@router.callback_query(F.data == "order:use_subscription", OrderStates.preview)
async def use_subscription(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    from datetime import datetime, timezone

    if (user.bonus_postcards or 0) <= 0:
        await callback.answer(
            "❌ У вас нет открыток из абонемента. Купите пакет в разделе «💳 Абонемент».",
            show_alert=True,
        )
        return

    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))
    payload = {f["name"]: data.get(f["name"], "") for f in scenario}

    # Списываем 1 открытку
    user.bonus_postcards -= 1

    order = Order(
        user_id=user.id,
        template_id=data["template_id"],
        data=payload,
        amount=Decimal("0"),
        promo_code=f"ABONEMENT:{user.bonus_postcards + 1}",
        status="paid",
    )
    order.paid_at = datetime.now(timezone.utc)

    session.add(order)
    await session.flush()

    order.payment_inv_id = order.id
    await session.flush()

    from app.config import settings
    card_url = f"{settings.web_base_url}/card/{order.public_id}"

    await callback.message.edit_text(
        "🎁 <b>Открытка из абонемента!</b>\n\n"
        f"📋 Номер: <code>{order.public_id[:8]}</code>\n"
        f"🎨 Шаблон: {data.get('template_title', '')}\n"
        f"💰 Сумма: <b>0 ₽</b>\n"
        f"💳 Списано из абонемента. Осталось открыток: <b>{user.bonus_postcards}</b>\n\n"
        "🔗 <b>Ссылка на открытку:</b>\n"
        f"<code>{card_url}</code>\n\n"
        "Скопируйте ссылку и перешлите получателю.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Открыть", url=card_url)],
            [InlineKeyboardButton(
                text="📦 Мои заказы", callback_data="menu:orders"
            )],
        ]),
    )
    await state.clear()
    await callback.answer("Открытка из абонемента создана")


# ============ Подсказки текста ============

@router.callback_query(F.data == "text_suggest:open")
async def open_text_suggestions(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await callback.answer()

    data = await state.get_data()
    occasion = data.get("template_occasion", "")
    templates = get_templates(occasion)

    # Подставляем {name}, {signature}
    rendered = [render_template(t, data) for t in templates]

    # Сохраняем в state для text_apply
    await state.update_data(_suggestions=rendered)

    await callback.message.edit_text(
        "💡 <b>Готовые фразы</b>\n\n"
        "Выберите, что подходит лучше — можно потом отредактировать.\n\n"
        f"<i>Категория: {data.get('template_title', occasion)}</i>",
        reply_markup=suggestions_list_keyboard(rendered),
    )


@router.callback_query(F.data.startswith("text_apply:"))
async def apply_suggestion(
    callback: CallbackQuery, state: FSMContext
):
    await callback.answer()

    idx = int(callback.data.split(":")[1])
    data = await state.get_data()
    suggestions = data.get("_suggestions", [])

    if idx >= len(suggestions):
        await callback.answer("Фраза не найдена", show_alert=True)
        return

    chosen = suggestions[idx]

    await state.update_data(_chosen_text=chosen)

    await callback.message.edit_text(
        "👁 <b>Как это будет выглядеть?</b>\n\n"
        f"<blockquote>{chosen}</blockquote>\n\n"
        "Подходит?",
        reply_markup=apply_preview_keyboard(),
    )


@router.callback_query(F.data == "text_use_this")
async def use_suggestion(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await callback.answer("Текст подставлен")

    data = await state.get_data()
    chosen = data.get("_chosen_text", "")

    if not chosen:
        await callback.answer("Текст не найден", show_alert=True)
        return

    # Записываем как main_text (или confession, если это годовщина)
    scenario = get_scenario(data.get("template_occasion", ""))
    idx = data.get("field_idx", 0)

    if idx < len(scenario):
        field = scenario[idx]
        await state.update_data(**{
            field["name"]: chosen,
            "field_idx": idx + 1,
        })

        # Убираем служебные поля
        await state.update_data(_chosen_text=None, _suggestions=None)

        # Идём к следующему шагу
        await callback.message.edit_text(
            "✅ Текст подставлен!",
        )
        await _advance(callback, state, session)


@router.callback_query(F.data == "text_manual")
async def back_to_manual(
    callback: CallbackQuery, state: FSMContext
):
    await callback.answer()

    data = await state.get_data()
    scenario = get_scenario(data.get("template_occasion", ""))
    idx = data.get("field_idx", 0)

    if idx >= len(scenario):
        return

    field = scenario[idx]
    label = f"{idx + 1}️⃣ {field['label']}"

    await state.update_data(_chosen_text=None)
    await callback.message.edit_text(
        label + "\n\n<i>Напишите свой текст:</i>",
        reply_markup=suggest_button_keyboard(),
    )
