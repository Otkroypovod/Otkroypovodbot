"""Отзывы: покупка + один отзыв на пользователя."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.catalog import get_main_menu_keyboard
from app.bot.keyboards.reviews import (
    confirm_delete_review_keyboard,
    my_review_keyboard,
    STARS,
    after_review_keyboard,
    back_to_reviews_keyboard,
    cancel_review_keyboard,
    rating_keyboard,
    reviews_main_keyboard,
)
from app.bot.states import ReviewStates
from app.models import Order, Review, User, UserCard

router = Router(name="reviews")


# ============ Helpers ============

async def _has_purchased(session: AsyncSession, user_id: int) -> bool:
    """Был ли хоть один оплаченный заказ или опубликованная WebApp-открытка?"""
    orders = (await session.execute(
        select(func.count()).select_from(Order)
        .where(Order.user_id == user_id)
        .where(Order.status.in_(["paid", "delivered"]))
    )).scalar_one()
    if orders and orders > 0:
        return True

    cards = (await session.execute(
        select(func.count()).select_from(UserCard)
        .where(UserCard.user_id == user_id)
        .where(UserCard.status.in_(["published", "responded"]))
    )).scalar_one()
    return bool(cards and cards > 0)


async def _get_user_review(
    session: AsyncSession, user_id: int
) -> Review | None:
    return (await session.execute(
        select(Review).where(Review.user_id == user_id)
    )).scalar_one_or_none()


# ============ Список отзывов ============

@router.callback_query(F.data == "menu:reviews")
async def show_reviews(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    avg_result = await session.execute(
        select(func.avg(Review.rating), func.count(Review.id))
        .where(Review.is_published.is_(True))
    )
    avg, count = avg_result.one()
    avg = float(avg) if avg else 0.0
    count = int(count) if count else 0

    user_review = await _get_user_review(session, user.id)
    has_review = user_review is not None
    can_leave = (not has_review) and await _has_purchased(session, user.id)

    if count == 0:
        text = "⭐ <b>Отзывы</b>\n\nПока нет отзывов."
    else:
        rounded = round(avg)
        stars = STARS.get(rounded, "⭐")
        text = (
            f"⭐ <b>Отзывы</b>\n\n"
            f"{stars} <b>{avg:.1f}</b> из 5 · {count} отзыв(ов)\n"
        )
        result = await session.execute(
            select(Review)
            .where(Review.is_published.is_(True))
            .order_by(desc(Review.created_at))
            .limit(5)
        )
        for r in result.scalars().all():
            name = "Аноним"
            try:
                if r.user and r.user.first_name:
                    name = r.user.first_name
            except Exception:
                pass
            stars_r = STARS.get(r.rating or 0, "⭐")
            created = (
                r.created_at.strftime("%d.%m.%Y")
                if r.created_at else "—"
            )
            text += (
                f"\n{stars_r} <b>{name}</b> · {created}\n"
                f"{r.text or ''}\n"
            )

    if has_review:
        stars_mine = STARS.get(user_review.rating or 0, "?")
        if user_review.is_published:
            text += f"\n\n📝 <b>Ваш отзыв:</b> {stars_mine} (опубликован)"
        else:
            text += f"\n\n📝 <b>Ваш отзыв:</b> {stars_mine} (на модерации)"
    elif can_leave:
        text += (
            "\n\n✍️ Вы можете оставить отзыв — вы уже покупали открытку!"
        )
    else:
        text += (
            "\n\n💡 <i>Оставить отзыв можно после первой покупки.</i>"
        )

    try:
        await callback.message.edit_text(
            text, reply_markup=reviews_main_keyboard(has_review)
        )
    except Exception:
        await callback.message.answer(
            text, reply_markup=reviews_main_keyboard(has_review)
        )


# ============ Мой отзыв ============

@router.callback_query(F.data == "review:my")
async def show_my_review(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    user_review = await _get_user_review(session, user.id)
    if user_review is None:
        await callback.answer("У вас пока нет отзыва", show_alert=True)
        return

    stars = STARS.get(user_review.rating or 0, "?")
    status = (
        "✅ опубликован" if user_review.is_published
        else "⏸ на модерации"
    )
    created = (
        user_review.created_at.strftime("%d.%m.%Y %H:%M")
        if user_review.created_at else "—"
    )

    await callback.message.edit_text(
        f"📝 <b>Ваш отзыв</b>\n\n"
        f"{stars} · {status}\n"
        f"<i>{created}</i>\n\n"
        f"{user_review.text or '(без текста)'}",
        reply_markup=my_review_keyboard(),
    )


# ============ Оставить отзыв ============

@router.callback_query(F.data == "review:add")
async def start_review(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
):
    existing = await _get_user_review(session, user.id)
    if existing:
        await callback.answer(
            "Вы уже оставили отзыв. Спасибо!",
            show_alert=True,
        )
        return

    if not await _has_purchased(session, user.id):
        await callback.answer(
            "Оставить отзыв можно после первой покупки.\n"
            "Купите открытку — и возвращайтесь!",
            show_alert=True,
        )
        return

    await state.set_state(ReviewStates.entering_rating)
    await callback.message.edit_text(
        "✍️ <b>Оставить отзыв</b>\n\n"
        "Шаг 1/2. Оцените бота от 1 до 5 звёзд:",
        reply_markup=rating_keyboard(),
    )
    await callback.answer()


@router.callback_query(
    F.data.startswith("review:rate:"), ReviewStates.entering_rating
)
async def process_rating(callback: CallbackQuery, state: FSMContext):
    rating = int(callback.data.split(":")[2])
    await state.update_data(rating=rating)
    await state.set_state(ReviewStates.entering_text)
    await callback.answer()
    await callback.message.edit_text(
        f"Оценка: {STARS[rating]}\n\n"
        "<b>Шаг 2/2.</b> Напишите отзыв (до 500 символов):",
        reply_markup=cancel_review_keyboard(),
    )


@router.message(ReviewStates.entering_text)
async def process_review_text(
    message: Message, state: FSMContext, session: AsyncSession, user: User
):
    if await _get_user_review(session, user.id):
        await state.clear()
        await message.answer(
            "❌ Вы уже оставили отзыв. Спасибо!",
            reply_markup=await get_main_menu_keyboard(session),
        )
        return

    if not await _has_purchased(session, user.id):
        await state.clear()
        await message.answer(
            "❌ Оставить отзыв можно только после первой покупки.",
            reply_markup=await get_main_menu_keyboard(session),
        )
        return

    text = (message.text or "").strip()
    if not text or len(text) > 500:
        await message.answer(
            "❌ Отзыв от 1 до 500 символов. Попробуйте ещё:"
        )
        return

    data = await state.get_data()
    rating = data.get("rating", 5)

    review = Review(
        user_id=user.id,
        rating=rating,
        text=text,
        is_published=False,
    )
    session.add(review)
    await session.flush()

    await state.clear()
    await message.answer(
        "✅ <b>Спасибо за отзыв!</b>\n\n"
        "Он отправлен на модерацию. Опубликуем в течение суток.",
        reply_markup=after_review_keyboard(),
    )


@router.callback_query(F.data == "review:cancel")
async def cancel_review(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
):
    await state.clear()
    await callback.message.edit_text(
        "Отзыв отменён.",
        reply_markup=await get_main_menu_keyboard(session),
    )
    await callback.answer()


# ============ Удаление своего отзыва ============

@router.callback_query(F.data == "review:delete_my")
async def ask_delete_my_review(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer()

    user_review = await _get_user_review(session, user.id)
    if user_review is None:
        await callback.answer(
            "У вас нет отзыва для удаления", show_alert=True
        )
        return

    await callback.message.edit_text(
        "🗑 <b>Удалить свой отзыв?</b>\n\n"
        "Он будет удалён с сервера. Если захотите — сможете "
        "оставить новый (если покупали открытку).",
        reply_markup=confirm_delete_review_keyboard(),
    )


@router.callback_query(F.data == "review:delete_my_confirm")
async def do_delete_my_review(
    callback: CallbackQuery, session: AsyncSession, user: User
):
    await callback.answer("Удаляю...")

    user_review = await _get_user_review(session, user.id)
    if user_review is None:
        await callback.answer("Отзыв не найден", show_alert=True)
        return

    await session.delete(user_review)
    await session.flush()

    await callback.message.edit_text(
        "🗑 <b>Ваш отзыв удалён.</b>\n\n"
        "Спасибо, что были с нами! Если захотите — "
        "можете оставить новый отзыв в любой момент.",
        reply_markup=await get_main_menu_keyboard(session),
    )
