from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.keyboards.menus import main_menu
from bot.config import settings

router = Router()

WELCOME = (
    "👋 <b>Привет!</b>\n\n"
    "Я помогу сжать видео под лимиты Telegram и извлечь звук в MP3.\n\n"
    "Выбери действие ниже 👇"
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        WELCOME,
        reply_markup=main_menu(is_admin=settings.is_admin(message.from_user.id)),
    )


@router.callback_query(F.data == "menu:back")
async def back_to_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        WELCOME,
        reply_markup=main_menu(is_admin=settings.is_admin(callback.from_user.id)),
    )
    await callback.answer()


@router.callback_query(F.data == "action:cancel")
async def action_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Отменено. Возвращайся, когда понадоблюсь 👋")
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def help_cb(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "❓ <b>Как пользоваться</b>\n\n"
        "📹 <b>Сжать видео</b>\n"
        "1. Нажми «Сжать видео».\n"
        "2. Отправь видео.\n"
        "3. Выбери целевой размер.\n\n"
        "🎵 <b>Извлечь аудио</b>\n"
        "1. Нажми «Извлечь аудио».\n"
        "2. Отправь видео или кружочек.\n"
        "3. Получи MP3.\n\n"
        "⚠️ Пока принимаю файлы до 20 МБ — это ограничение Telegram Bot API.",
        reply_markup=main_menu(is_admin=settings.is_admin(callback.from_user.id)),
    )
    await callback.answer()
