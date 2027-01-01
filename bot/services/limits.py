from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.db.models import User
from bot.db.repo import has_premium, reset_daily_if_needed


async def check_limit(
    session: AsyncSession, user: User, kind: str
) -> tuple[bool, int]:
    """
    Возвращает (разрешено ли, сколько осталось).
    Если premium — осталось = -1 (безлимит).
    """
    await reset_daily_if_needed(session, user)
    if has_premium(user):
        return True, -1

    if kind == "compress":
        used = user.daily_compressions
        limit = settings.free_daily_compressions
    elif kind == "audio":
        used = user.daily_audio
        limit = settings.free_daily_audio
    else:
        raise ValueError(f"Unknown kind: {kind}")

    if used >= limit:
        return False, 0
    return True, limit - used


def limit_exceeded_text(kind: str) -> str:
    if kind == "compress":
        return (
            "🚫 <b>Дневной лимит сжатий исчерпан.</b>\n\n"
            f"Бесплатно доступно {settings.free_daily_compressions} сжатия в день.\n"
            "Лимит обновится завтра. Скоро добавим Premium — без ограничений."
        )
    return (
        "🚫 <b>Дневной лимит извлечений исчерпан.</b>\n\n"
        f"Бесплатно доступно {settings.free_daily_audio} извлечения в день.\n"
        "Лимит обновится завтра. Скоро добавим Premium — без ограничений."
    )

def format_left_text(user: User, kind: str, left: int | None = None) -> str:
    """
    Возвращает красивый текст остатка лимита.
    Для Premium — '♾ Безлимит (Premium)'.
    Для обычных — число.
    Если left не передан, считает по текущему user.
    """
    if has_premium(user):
        return "♾ Безлимит (Premium)"

    if left is None:
        if kind == "compress":
            left = max(settings.free_daily_compressions - user.daily_compressions, 0)
        elif kind == "audio":
            left = max(settings.free_daily_audio - user.daily_audio, 0)
        else:
            raise ValueError(f"Unknown kind: {kind}")

    return str(left)