import shutil

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.db.repo import (
    get_or_create_user,
    has_premium,
    increment_audio,
    log_usage,
)
from bot.keyboards.menus import cancel_menu
from bot.services.audio import extract_audio
from bot.services.common import FFmpegError
from bot.services.limits import check_limit, format_left_text, limit_exceeded_text
from bot.utils.files import human_size, is_video_document, make_tmp_dir

router = Router()


class ExtractAudioSG(StatesGroup):
    waiting_video = State()


@router.callback_query(F.data == "menu:extract_audio")
async def start_extract(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    user = await get_or_create_user(
        session, callback.from_user.id, callback.from_user.username
    )
    allowed, left = await check_limit(session, user, "audio")
    if not allowed:
        await callback.answer()
        await callback.message.answer(limit_exceeded_text("audio"))
        return

    left_text = format_left_text(user, "audio", left)
    premium_line = ""
    if has_premium(user) and user.premium_until:
        premium_line = (
            f"\n⭐ Premium активен до <b>"
            f"{user.premium_until.strftime('%d.%m.%Y')}</b>"
        )

    await state.set_state(ExtractAudioSG.waiting_video)
    await callback.message.edit_text(
        "🎵 <b>Извлечение аудио</b>\n\n"
        "Отправь видео-сообщение, файл-документ с видео, гифку или кружочек — "
        "я извлеку звук в MP3.\n\n"
        f"⚠️ Лимит: до {settings.max_download_mb} МБ.\n"
        f"🎁 Осталось бесплатных извлечений сегодня: <b>{left_text}</b>"
        f"{premium_line}",
        reply_markup=cancel_menu(),
    )
    await callback.answer()


@router.message(
    ExtractAudioSG.waiting_video,
    F.video | F.video_note | F.animation | F.document,
)
async def got_video(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    media = message.video or message.video_note or message.animation or message.document

    if message.document and not is_video_document(message.document):
        await message.answer(
            "🤔 Нужен видеофайл (mp4, mov, mkv, webm, avi)."
        )
        return

    file_id = media.file_id
    file_size = getattr(media, "file_size", 0) or 0
    duration = getattr(media, "duration", 0) or 0

    if file_size and file_size > settings.max_download_mb * 1024 * 1024:
        await message.answer(
            f"😕 Файл слишком большой: {human_size(file_size)}. "
            f"Пока принимаю до {settings.max_download_mb} МБ."
        )
        return

    status = await message.answer("⏳ Извлекаю аудио...")
    src_dir = make_tmp_dir(settings.tmp_dir, message.from_user.id, file_id)
    src = src_dir / "input.mp4"
    dst = src_dir / "audio.mp3"

    try:
        tg_file = await message.bot.get_file(file_id)
        await message.bot.download_file(tg_file.file_path, destination=src)

        await extract_audio(src, dst)

        user = await get_or_create_user(
            session, message.from_user.id, message.from_user.username
        )
        is_unlimited = has_premium(user) or settings.is_admin(user.user_id)
        if not is_unlimited:
            await increment_audio(session, user)

        await log_usage(session, message.from_user.id, "audio")

        left_text = format_left_text(user, "audio")

        new_size = dst.stat().st_size
        size_line = human_size(file_size) if file_size else "неизвестно"
        duration_line = f"{duration} сек" if duration else "—"

        await status.edit_text("📤 Отправляю результат...")
        await message.answer_audio(
            FSInputFile(dst, filename="audio.mp3"),
            caption=(
                "✅ <b>Готово!</b>\n"
                f"Исходник: {size_line} · {duration_line}\n"
                f"Аудио MP3: <b>{human_size(new_size)}</b>"
            ),
        )
        await status.edit_text(
            f"✅ Готово! Осталось бесплатных извлечений сегодня: <b>{left_text}</b>"
        )
    except FFmpegError as e:
        await status.edit_text(
            "😔 Не удалось извлечь аудио.\n"
            f"<code>{e}</code>"
        )
    except Exception:
        await status.edit_text("😔 Что-то пошло не так. Попробуй ещё раз позже.")
        raise
    finally:
        await state.clear()
        shutil.rmtree(src_dir, ignore_errors=True)


@router.message(ExtractAudioSG.waiting_video)
async def wrong_type(message: Message) -> None:
    await message.answer(
        "🤔 Это не видео. Пришли видео-сообщение, файл-документ с видео, "
        "гифку или кружочек."
    )
