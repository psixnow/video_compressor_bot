from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📹 Сжать видео", callback_data="menu:compress")
    kb.button(text="🎵 Извлечь аудио", callback_data="menu:extract_audio")
    kb.button(text="⭐ Premium", callback_data="menu:premium")
    kb.button(text="ℹ️ Помощь", callback_data="menu:help")
    kb.adjust(1)
    return kb.as_markup()


def target_size_menu(current_mb: float | None) -> InlineKeyboardMarkup:
    """
    Показывает варианты целевого размера меньше текущего размера файла.
    С локальным Bot API доступны большие лимиты — до 1500 МБ.
    """
    kb = InlineKeyboardBuilder()
    all_sizes = (2, 5, 10, 20, 50, 100, 250, 500, 1000, 1500)

    if current_mb is None or current_mb <= 0:
        sizes = list(all_sizes)
    else:
        sizes = [s for s in all_sizes if s < current_mb]

    for s in sizes:
        kb.button(text=f"До {s} МБ", callback_data=f"size:{s}")

    kb.button(text="⬅️ Назад", callback_data="menu:back")

    rows = []
    n = len(sizes)
    i = 0
    while i < n:
        rows.append(min(2, n - i))
        i += 2
    rows.append(1)
    kb.adjust(*rows)
    return kb.as_markup()


def cancel_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="action:cancel")
    return kb.as_markup()