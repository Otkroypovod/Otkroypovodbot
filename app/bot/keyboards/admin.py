from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def admin_main_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    # Генераторы по поводам (новое)
    kb.row(InlineKeyboardButton(
        text="📋 Генераторы по поводам",
        callback_data="admin:gen_occasions_list",
    ))

    # Архив старых FSM-шаблонов
    kb.row(InlineKeyboardButton(
        text="📦 Архив шаблонов (FSM)",
        callback_data="admin:list_templates",
    ))

    # Существующие разделы
    kb.row(InlineKeyboardButton(
        text="➕ Добавить открытку",
        callback_data="admin:add_template",
    ))
    kb.row(InlineKeyboardButton(
        text="🎟 Промокоды",
        callback_data="admin:promo_list",
    ))
    kb.row(InlineKeyboardButton(
        text="💳 Пакеты абонемента",
        callback_data="admin:packs_list",
    ))
    kb.row(InlineKeyboardButton(
        text="📁 Категории меню",
        callback_data="admin:sections_list",
    ))
    kb.row(InlineKeyboardButton(
        text="🎨 Загруженные HTML",
        callback_data="admin:generators_list",
    ))
    kb.row(InlineKeyboardButton(
        text="⭐ Отзывы на модерации",
        callback_data="admin:reviews_list",
    ))
    kb.row(InlineKeyboardButton(
        text="📊 Статистика и воронка",
        callback_data="admin:stats",
    ))
    kb.row(InlineKeyboardButton(
        text="📈 Источники трафика (UTM)",
        callback_data="admin:top_sources",
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню",
        callback_data="menu:main",
    ))
    return kb.as_markup()


def admin_occasions_keyboard() -> InlineKeyboardMarkup:
    """Старый выбор повода (FSM). Оставлен для совместимости."""
    kb = InlineKeyboardBuilder()
    occasions = [
        ("birthday", "🎂 День рождения"),
        ("valentine", "❤️ 14 февраля"),
        ("anniversary", "💍 Годовщина"),
        ("party", "🍻 Тусовка"),
        ("beer_day", "🍺 День пива"),
        ("new_year", "🎄 Новый год"),
        ("defender_day", "🎖 23 февраля"),
        ("march8", "🌷 8 марта"),
        ("meetup", "📅 Бронь встречи"),
    ]
    for code, title in occasions:
        kb.row(InlineKeyboardButton(
            text=title, callback_data=f"admin:new_occasion:{code}"
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    return kb.as_markup()


def admin_templates_list_keyboard(templates: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for t in templates:
        status = "✅" if t["is_active"] else "⏸"
        kb.row(InlineKeyboardButton(
            text=f"{status} {t['title']} [{t['occasion']}] — {t['price']}₽",
            callback_data=f"admin:edit_template:{t['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="← Назад", callback_data="admin:main"
    ))
    return kb.as_markup()


def admin_template_actions_keyboard(
    template_id: int, is_active: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle_text = "⏸ Скрыть" if is_active else "▶️ Показать"
    kb.row(InlineKeyboardButton(
        text=toggle_text,
        callback_data=f"admin:toggle_template:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="✏️ Изменить цену",
        callback_data=f"admin:edit_price:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить",
        callback_data=f"admin:delete_template:{template_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:list_templates"
    ))
    return kb.as_markup()


def admin_confirm_delete_keyboard(template_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Да, удалить",
            callback_data=f"admin:confirm_delete:{template_id}",
        ),
        InlineKeyboardButton(
            text="← Отмена",
            callback_data=f"admin:edit_template:{template_id}",
        ),
    )
    return kb.as_markup()


def admin_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отменить", callback_data="admin:main"
    ))
    return kb.as_markup()


def admin_promo_list_keyboard(promos: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in promos:
        status = "✅" if p["is_active"] else "⏸"
        uses = (
            f"{p['uses']}/{p['max_uses']}"
            if p["max_uses"] else f"{p['uses']}/∞"
        )
        target = ""
        if p.get("applicable_template_ids"):
            target = f" 🎯{len(p['applicable_template_ids'])}"
        kb.row(InlineKeyboardButton(
            text=(
                f"{status} {p['code']} −{p['discount_percent']}% "
                f"({uses}){target}"
            ),
            callback_data=f"admin:promo_view:{p['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="➕ Создать промокод", callback_data="admin:promo_add"
    ))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="admin:main"))
    return kb.as_markup()


def admin_promo_actions_keyboard(
    promo_id: int, is_active: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle = "⏸ Выключить" if is_active else "✅ Включить"
    kb.row(InlineKeyboardButton(
        text=toggle, callback_data=f"admin:promo_toggle:{promo_id}"
    ))
    kb.row(InlineKeyboardButton(
        text="🎯 Привязка к открыткам",
        callback_data=f"admin:promo_edit_targets:{promo_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="📁 Привязка к категориям",
        callback_data=f"admin:promo_edit_occasions:{promo_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="📅 Дата начала",
        callback_data=f"admin:promo_edit_dates:{promo_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить промокод",
        callback_data=f"admin:promo_delete:{promo_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:promo_list"
    ))
    return kb.as_markup()


def admin_promo_targets_keyboard(
    templates: list[dict], selected_ids: list[int] | None
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    selected = set(selected_ids) if selected_ids else set()
    is_all = not selected_ids
    mark_all = "✅ " if is_all else ""
    kb.row(InlineKeyboardButton(
        text=f"{mark_all}🌐 Все открытки",
        callback_data="admin:promo_target_all",
    ))
    for t in templates:
        mark = "✅ " if t["id"] in selected else ""
        kb.row(InlineKeyboardButton(
            text=f"{mark}{t['title']} [{t['occasion']}] — {t['price']}₽",
            callback_data=f"admin:promo_target_toggle:{t['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="➡️ Готово", callback_data="admin:promo_target_done"
    ))
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:promo_target_cancel"
    ))
    return kb.as_markup()


def admin_promo_occasions_keyboard(
    occasions: list[tuple[str, str]],
    selected: list[str] | None,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    sel = set(selected) if selected else set()
    mark_all = "✅ " if not selected else ""
    kb.row(InlineKeyboardButton(
        text=f"{mark_all}🌐 Все категории",
        callback_data="admin:promo_occasion_all",
    ))
    for code, title in occasions:
        mark = "✅ " if code in sel else ""
        kb.row(InlineKeyboardButton(
            text=f"{mark}{title}",
            callback_data=f"admin:promo_occasion_toggle:{code}",
        ))
    kb.row(InlineKeyboardButton(
        text="➡️ Готово",
        callback_data="admin:promo_occasion_done",
    ))
    kb.row(InlineKeyboardButton(
        text="❌ Отмена",
        callback_data="admin:promo_list",
    ))
    return kb.as_markup()


# ============ Категории (MenuSection) ============

def admin_sections_list_keyboard(sections: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for s in sections:
        status = "✅" if s["is_active"] else "⏸"
        kb.row(InlineKeyboardButton(
            text=f"{status} {s['title']} [{s['code']}]",
            callback_data=f"admin:section_view:{s['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="➕ Добавить категорию",
        callback_data="admin:section_add",
    ))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="admin:main"))
    return kb.as_markup()


def admin_section_actions_keyboard(
    section_id: int, is_active: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle = "⏸ Скрыть" if is_active else "✅ Показать"
    kb.row(
        InlineKeyboardButton(
            text="✏️ Название",
            callback_data=f"admin:section_edit_title:{section_id}",
        ),
        InlineKeyboardButton(
            text="🎨 Эмодзи",
            callback_data=f"admin:section_edit_emoji:{section_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="🌈 Цвета и оформление (JSON)",
        callback_data=f"admin:section_edit_meta:{section_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="📝 Описание",
        callback_data=f"admin:section_edit_desc:{section_id}",
    ))
    kb.row(
        InlineKeyboardButton(
            text="⬆️",
            callback_data=f"admin:section_up:{section_id}",
        ),
        InlineKeyboardButton(
            text="⬇️",
            callback_data=f"admin:section_down:{section_id}",
        ),
        InlineKeyboardButton(
            text=toggle,
            callback_data=f"admin:section_toggle:{section_id}",
        ),
    )
    kb.row(InlineKeyboardButton(
        text="⏸ Скрыть все шаблоны в категории",
        callback_data=f"admin:section_hide_templates:{section_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить",
        callback_data=f"admin:section_delete:{section_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:sections_list"
    ))
    return kb.as_markup()


def admin_section_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:sections_list"
    ))
    return kb.as_markup()


# ============ Пакеты абонемента ============

def admin_packs_list_keyboard(packs: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in packs:
        status = "✅" if p["is_active"] else "⏸"
        kb.row(InlineKeyboardButton(
            text=(
                f"{status} {p['emoji']} {p['title']} — "
                f"{p['count']} шт. за {int(p['amount'])} ₽"
            ),
            callback_data=f"admin:pack_view:{p['id']}",
        ))
    kb.row(InlineKeyboardButton(
        text="➕ Создать пакет", callback_data="admin:pack_add"
    ))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="admin:main"))
    return kb.as_markup()


def admin_pack_actions_keyboard(
    pack_id: int, is_active: bool
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    toggle = "⏸ Скрыть" if is_active else "✅ Показать"
    kb.row(InlineKeyboardButton(
        text=toggle, callback_data=f"admin:pack_toggle:{pack_id}"
    ))
    kb.row(InlineKeyboardButton(
        text="💰 Изменить цену",
        callback_data=f"admin:pack_edit_amount:{pack_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="📦 Изменить количество",
        callback_data=f"admin:pack_edit_count:{pack_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="🗑 Удалить",
        callback_data=f"admin:pack_delete:{pack_id}",
    ))
    kb.row(InlineKeyboardButton(
        text="← К списку", callback_data="admin:packs_list"
    ))
    return kb.as_markup()


def admin_pack_cancel_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="❌ Отмена", callback_data="admin:packs_list"
    ))
    return kb.as_markup()
