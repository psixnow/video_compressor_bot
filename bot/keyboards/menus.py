from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu(is_admin: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📹 Сжать видео", callback_data="menu:compress")
    kb.button(text="🎵 Извлечь аудио", callback_data="menu:extract_audio")
    kb.button(text="⭐ Premium", callback_data="menu:premium")
    kb.button(text="ℹ️ Помощь", callback_data="menu:help")
    if is_admin:
        kb.button(text="👑 Админ-панель", callback_data="admin:panel")
    kb.adjust(1)
    return kb.as_markup()


def target_size_menu(current_mb: float | None) -> InlineKeyboardMarkup:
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


def admin_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 Статистика", callback_data="admin:stats")
    kb.button(text="👥 Последние пользователи", callback_data="admin:users")
    kb.button(text="🎁 Выдать Premium по ID", callback_data="admin:grant")
    kb.button(text="💳 Последние платежи", callback_data="admin:payments")
    kb.button(text="⬅️ В главное меню", callback_data="menu:back")
    kb.adjust(1)
    return kb.as_markup()


def admin_user_actions(user_id: int, is_premium: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_premium:
        kb.button(text="❌ Снять Premium", callback_data=f"admin:revoke:{user_id}")
    kb.button(text="🎁 Выдать 30 дней", callback_data=f"admin:give30:{user_id}")
    kb.button(text="⬅️ Назад", callback_data="admin:users")
    kb.adjust(1)
    return kb.as_markup()
