from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.db.repo import (
    find_user_by_id_or_username,
    get_admin_stats,
    get_recent_payments,
    get_recent_users,
    grant_premium,
    has_premium,
    revoke_premium,
)
from bot.keyboards.menus import admin_menu, admin_user_actions, main_menu

router = Router()


class AdminGrantSG(StatesGroup):
    waiting_user = State()
    waiting_days = State()


def _is_admin(user_id: int) -> bool:
    return settings.is_admin(user_id)


def _deny(callback: CallbackQuery) -> None:
    # ничего не делаем, просто убираем часики
    return


@router.callback_query(F.data == "admin:panel")
async def admin_panel(callback: CallbackQuery) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await callback.message.edit_text(
        "👑 <b>Админ-панель</b>\n\nВыбери раздел:",
        reply_markup=admin_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery, session: AsyncSession) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    s = await get_admin_stats(session)
    text = (
        "📊 <b>Статистика бота</b>\n\n"
        f"👥 Всего пользователей: <b>{s['total_users']}</b>\n"
        f"🆕 Новых сегодня: <b>{s['new_today']}</b>\n"
        f"⭐ Активных Premium: <b>{s['active_premium']}</b>\n\n"
        f"📹 Всего сжатий видео: <b>{s['total_compressions']}</b>\n"
        f"🎵 Всего извлечений аудио: <b>{s['total_audio']}</b>\n\n"
        f"💳 Платежей: <b>{s['payments_count']}</b>\n"
        f"🌟 Заработано Stars: <b>{s['total_stars']}</b>\n"
    )
    await callback.message.edit_text(text, reply_markup=admin_menu())
    await callback.answer()


@router.callback_query(F.data == "admin:users")
async def admin_users(callback: CallbackQuery, session: AsyncSession) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    users = await get_recent_users(session, limit=10)
    if not users:
        await callback.message.edit_text(
            "Пользователей пока нет.",
            reply_markup=admin_menu(),
        )
        await callback.answer()
        return

    lines = ["👥 <b>Последние 10 пользователей:</b>\n"]
    for u in users:
        prem = "⭐" if has_premium(u) else ""
        uname = f"@{u.username}" if u.username else "без username"
        lines.append(f"• <code>{u.user_id}</code> {uname} {prem}")
    lines.append("\nНажми на пользователя, чтобы выдать/снять Premium:")

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    buttons = []
    for u in users:
        label = f"{u.user_id} {('@' + u.username) if u.username else ''} {'⭐' if has_premium(u) else ''}"
        buttons.append(
            [InlineKeyboardButton(text=label.strip(), callback_data=f"admin:user:{u.user_id}")]
        )
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin:panel")])

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:user:"))
async def admin_user_detail(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])
    user = await session.get(type(await get_recent_users(session, 1)[0]) if False else __import__("bot.db.models", fromlist=["User"]).User, user_id)
    # проще:
    from bot.db.models import User

    user = await session.get(User, user_id)
    if user is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    prem = "активен" if has_premium(user) else "нет"
    until = (
        user.premium_until.strftime("%d.%m.%Y %H:%M")
        if user.premium_until
        else "—"
    )
    text = (
        f"👤 <b>Пользователь</b>\n\n"
        f"ID: <code>{user.user_id}</code>\n"
        f"Username: @{user.username or '—'}\n"
        f"Premium: <b>{prem}</b> (до {until})\n"
        f"Сжатий сегодня: {user.daily_compressions}\n"
        f"Аудио сегодня: {user.daily_audio}\n"
    )
    await callback.message.edit_text(
        text,
        reply_markup=admin_user_actions(user.user_id, has_premium(user)),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:give30:"))
async def admin_give30(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])
    user = await grant_premium(session, user_id, days=30)
    if user is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    await callback.answer("Premium выдан на 30 дней ✅")
    await callback.message.edit_text(
        f"✅ Пользователю <code>{user_id}</code> выдан Premium на 30 дней.\n"
        f"Действует до: <b>{user.premium_until.strftime('%d.%m.%Y %H:%M')}</b>",
        reply_markup=admin_menu(),
    )


@router.callback_query(F.data.startswith("admin:revoke:"))
async def admin_revoke(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])
    user = await revoke_premium(session, user_id)
    if user is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    await callback.answer("Premium снят")
    await callback.message.edit_text(
        f"❌ Premium с пользователя <code>{user_id}</code> снят.",
        reply_markup=admin_menu(),
    )


@router.callback_query(F.data == "admin:payments")
async def admin_payments(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    payments = await get_recent_payments(session, limit=10)
    if not payments:
        await callback.message.edit_text(
            "Платежей пока не было.",
            reply_markup=admin_menu(),
        )
        await callback.answer()
        return

    lines = ["💳 <b>Последние 10 платежей:</b>\n"]
    for p in payments:
        lines.append(
            f"• <code>{p.user_id}</code> — <b>{p.amount} ⭐</b> "
            f"({p.created_at.strftime('%d.%m.%Y %H:%M')})"
        )
    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=admin_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:grant")
async def admin_grant_start(
    callback: CallbackQuery, state: FSMContext
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(AdminGrantSG.waiting_user)
    await callback.message.edit_text(
        "🎁 <b>Выдача Premium</b>\n\n"
        "Отправь <b>ID пользователя</b> (число) или <b>@username</b>.\n"
        "Для отмены нажми /cancel.",
    )
    await callback.answer()


@router.message(AdminGrantSG.waiting_user)
async def admin_grant_user(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        return
    if message.text.strip() == "/cancel":
        await state.clear()
        await message.answer("Отменено.", reply_markup=admin_menu())
        return

    await state.update_data(target=message.text.strip())
    await state.set_state(AdminGrantSG.waiting_days)
    await message.answer(
        "На сколько дней выдать Premium? Отправь число (например, 30)."
    )


@router.message(AdminGrantSG.waiting_days)
async def admin_grant_days(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    if not _is_admin(message.from_user.id):
        return
    if message.text.strip() == "/cancel":
        await state.clear()
        await message.answer("Отменено.", reply_markup=admin_menu())
        return

    if not message.text.strip().isdigit():
        await message.answer("Нужно число дней, например 30.")
        return

    days = int(message.text.strip())
    data = await state.get_data()
    query = data["target"]

    user = await find_user_by_id_or_username(session, query)
    if user is None:
        await state.clear()
        await message.answer(
            "Пользователь не найден в БД. Он должен хотя бы раз нажать /start.",
            reply_markup=admin_menu(),
        )
        return

    updated = await grant_premium(session, user.user_id, days=days)
    await state.clear()
    await message.answer(
        f"✅ Premium выдан пользователю <code>{updated.user_id}</code> на <b>{days}</b> дн.\n"
        f"Действует до: <b>{updated.premium_until.strftime('%d.%m.%Y %H:%M')}</b>",
        reply_markup=admin_menu(),
    )
