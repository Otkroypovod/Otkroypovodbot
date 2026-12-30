from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


STARS = {1: "⭐", 2: "⭐⭐", 3: "⭐⭐⭐", 4: "⭐⭐⭐⭐", 5: "⭐⭐⭐⭐⭐"}


def reviews_main_keyboard(has_review: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if has_review:
        kb.row(InlineKeyboardButton(
            text="📝 Мой отзыв", callback_data="review:my"
        ))
    else:
        kb.row(InlineKeyboardButton(
            text="✍️ Оставить отзыв", callback_data="review:add"
        ))
    kb.row(InlineKeyboardButton(
        text="🏠 В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def rating_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i in range(1, 6):
        kb.row(InlineKeyboardButton(
            text=STARS[i], callback_data=f"review:rate:{i}"
        ))
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="review:cancel"
    ))
    return kb.as_markup()


def cancel_review_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="review:cancel"
    ))
    return kb.as_markup()


def after_review_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="⭐ К отзывам", callback_data="menu:reviews"
    ))
    kb.row(InlineKeyboardButton(
        text="🏠 В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def back_to_reviews_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="← К отзывам", callback_data="menu:reviews"
    ))
    return kb.as_markup()


# ============ Админские клавиатуры ============

def admin_reviews_list_keyboard(reviews: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in reviews:
        status = "✅" if r["is_published"] else "⏸"
        rating = r.get("rating", 0)
        stars = STARS.get(rating, "?")
        text = r.get("text", "") or ""
        short = text[:30] + ("…" if len(text) > 30 else "")
        kb.row(InlineKeyboardButton(
            text=f"{status} {stars} — {short}",
            callback_data=f"admin:review_view:{r['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    return kb.as_markup()


def admin_review_actions_keyboard(
    review_id: int, is_published: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle_text = "⏸ Скрыть" if is_published else "✅ Опубликовать"
    kb.row(InlineKeyboardButton(
        text=toggle_text, callback_data=f"admin:review_toggle:{review_id}"
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить", callback_data=f"admin:review_delete:{review_id}"
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:reviews_list"
    ))
    return kb.as_markup()


def my_review_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить мой отзыв", callback_data="review:delete_my"
    ))
    kb.row(InlineKeyboardButton(
        text="← К отзывам", callback_data="menu:reviews"
    ))
    kb.row(InlineKeyboardButton(
        text="🏠 В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def confirm_delete_review_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, удалить",
            callback_data="review:delete_my_confirm",
        ),
        InlineKeyboardButton(
            text="← Отмена", callback_data="menu:reviews"
        ),
    )
    return kb.as_markup()
