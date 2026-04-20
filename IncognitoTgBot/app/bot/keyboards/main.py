from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)

BTN_SEARCH = "🔍 Найти собеседника"
BTN_STOP = "❌ Завершить чат"
BTN_CANCEL_SEARCH = "🚫 Отменить поиск"
BTN_PROFILE = "👤 Мой профиль"
BTN_FILTERS = "⚙️ Фильтры поиска"

ALL_BTN_TEXTS = {BTN_SEARCH, BTN_STOP, BTN_CANCEL_SEARCH, BTN_PROFILE, BTN_FILTERS}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_SEARCH)],
            [KeyboardButton(text=BTN_PROFILE), KeyboardButton(text=BTN_FILTERS)],
        ],
        resize_keyboard=True,
    )


def chat_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_STOP)]],
        resize_keyboard=True,
    )


def searching_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_CANCEL_SEARCH)]],
        resize_keyboard=True,
    )


def remove_keyboard() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def gender_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👨 Мужской", callback_data="gender:male"),
        InlineKeyboardButton(text="👩 Женский", callback_data="gender:female"),
    ]])


def preferred_gender_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👨 Парни", callback_data="pref_gender:male"),
            InlineKeyboardButton(text="👩 Девушки", callback_data="pref_gender:female"),
        ],
        [InlineKeyboardButton(text="🌍 Все равно", callback_data="pref_gender:any")],
    ])


def interests_keyboard(selected: list[str] | None = None) -> InlineKeyboardMarkup:
    selected = selected or []
    items = [
        ("🎮 Игры", "games"), ("🎵 Музыка", "music"), ("🎬 Кино", "movies"),
        ("📚 Книги", "books"), ("💻 IT", "it"), ("⚽ Спорт", "sport"),
        ("✈️ Путешествия", "travel"), ("🎨 Искусство", "art"),
        ("🍕 Еда", "food"), ("🐾 Животные", "animals"),
    ]
    rows = []
    for i in range(0, len(items), 2):
        row = []
        for label, key in items[i:i+2]:
            mark = "✅ " if key in selected else ""
            row.append(InlineKeyboardButton(text=f"{mark}{label}", callback_data=f"interest:{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="✅ Готово", callback_data="interest:done")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def skip_keyboard(callback_data: str = "skip") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⏭ Пропустить", callback_data=callback_data)
    ]])
