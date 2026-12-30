from aiogram.fsm.state import State, StatesGroup


class ConsentStates(StatesGroup):
    waiting = State()


class OrderStates(StatesGroup):
    choosing_occasion = State()
    viewing_catalog = State()
    viewing_template = State()
    filling = State()
    preview = State()


class PromoStates(StatesGroup):
    entering_code = State()


class ReviewStates(StatesGroup):
    entering_rating = State()
    entering_text = State()


class AdminStates(StatesGroup):
    in_panel = State()
    new_template_occasion = State()
    new_template_title = State()
    new_template_description = State()
    new_template_price = State()
    edit_price = State()
    # Редактирование шаблона
    edit_template_title = State()
    edit_template_description = State()
    edit_template_price = State()
    edit_template_category = State()
    upload_template_html = State()
    upload_template_meta = State()
    upload_preview = State()


class AdminPromoStates(StatesGroup):
    code = State()
    discount = State()
    max_uses = State()
    select_templates = State()
    edit_dates = State()


class AdminPackStates(StatesGroup):
    in_packs = State()
    new_pack_code = State()
    new_pack_title = State()
    new_pack_emoji = State()
    new_pack_count = State()
    new_pack_amount = State()
    new_pack_description = State()
    edit_pack_amount = State()
    edit_pack_count = State()


class UserReminderStates(StatesGroup):
    entering_title = State()
    entering_date = State()
    entering_text = State()


class AdminSectionStates(StatesGroup):
    in_sections = State()
    new_code = State()
    new_title = State()
    new_emoji = State()
    new_description = State()
    edit_title = State()
    edit_description = State()
    edit_emoji = State()
    upload_section_meta = State()


class WebAppCardStates(StatesGroup):
    preview = State()
    pending_payment = State()


class AdminGeneratorStates(StatesGroup):
    edit_gen_price = State()
    edit_gen_html = State()
    upload_gen_fields = State()
    in_generators = State()
    new_code = State()
    new_occasion = State()
    new_title = State()
    new_description = State()
    upload_html = State()
    edit_title = State()
    edit_description = State()
