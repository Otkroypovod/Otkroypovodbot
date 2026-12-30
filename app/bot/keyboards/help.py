from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def help_main_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="🛒 Как купить открытку", callback_data="help:topic:buy"
    ))
    kb.row(InlineKeyboardButton(
        text="📤 Как отправить получателю", callback_data="help:topic:send"
    ))
    kb.row(InlineKeyboardButton(
        text="💳 Оплата и возврат", callback_data="help:topic:payment"
    ))
    kb.row(InlineKeyboardButton(
        text="💳 Абонемент и промокоды", callback_data="help:topic:bonus"
    ))
    kb.row(InlineKeyboardButton(
        text="🐞 Техническая проблема", callback_data="help:topic:bug"
    ))
    kb.row(InlineKeyboardButton(
        text="💬 Связаться с поддержкой", callback_data="help:topic:contact"
    ))
    kb.row(InlineKeyboardButton(
        text="← В главное меню", callback_data="menu:main"
    ))
    return kb.as_markup()


def help_back_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="← К разделам помощи", callback_data="menu:help"
    ))
    return kb.as_markup()
