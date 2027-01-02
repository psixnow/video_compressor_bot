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
    increment_compressions,
    log_usage,
)
from bot.keyboards.menus import cancel_menu, target_size_menu
from bot.services.common import FFmpegError
from bot.services.limits import check_limit, format_left_text, limit_exceeded_text
from bot.services.video import compress_to_size, probe_duration
from bot.utils.files import human_size, is_video_document, make_tmp_dir

router = Router()


class CompressSG(StatesGroup):
    waiting_video = State()
    waiting_size = State()
    processing = State()


@router.callback_query(F.data == "menu:compress")
async def start_compress(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    user = await get_or_create_user(
        session, callback.from_user.id, callback.from_user.username
    )
    allowed, left = await check_limit(session, user, "compress")
    if not allowed:
        await callback.answer()
        await callback.message.answer(limit_exceeded_text("compress"))
        return

    left_text = format_left_text(user, "compress", left)
    premium_line = ""
    if has_premium(user) and user.premium_until:
        premium_line = (
            f"\n⭐ Premium активен до <b>"
            f"{user.premium_until.strftime('%d.%m.%Y')}</b>"
        )

    await state.set_state(CompressSG.waiting_video)
    await callback.message.edit_text(
        "📹 <b>Пришли видео</b>\n\n"
        "Подойдёт: видео-сообщение, файл-документ (mp4/mov/mkv/webm/avi), "
        "гифка или кружочек.\n\n"
        f"⚠️ Лимит: до {settings.max_download_mb} МБ.\n"
        f"🎁 Осталось бесплатных сжатий сегодня: <b>{left_text}</b>"
        f"{premium_line}",
        reply_markup=cancel_menu(),
    )
    await callback.answer()


@router.message(
    CompressSG.waiting_video,
    F.video | F.video_note | F.animation | F.document,
)
async def got_video(message: Message, state: FSMContext) -> None:
    media = message.video or message.video_note or message.animation or message.document

    if message.document and not is_video_document(message.document):
        await message.answer(
            "🤔 Этот документ не похож на видео.\n"
            "Поддерживаются: mp4, mov, mkv, webm, avi, m4v, 3gp."
        )
        return

    file_size = getattr(media, "file_size", 0) or 0
    duration = getattr(media, "duration", 0) or 0

    if file_size and file_size > settings.max_download_mb * 1024 * 1024:
        await message.answer(
            f"😕 Файл слишком большой: {human_size(file_size)}. "
            f"Пока принимаю до {settings.max_download_mb} МБ."
        )
        return

    current_mb = file_size / (1024 * 1024) if file_size else None

    if current_mb is not None and current_mb <= 2:
        await state.clear()
        await message.answer("Файл уже очень маленький — сжимать нечего 🙂")
        return

    await state.update_data(
        file_id=media.file_id,
        file_size=file_size,
        duration=duration,
    )
    await state.set_state(CompressSG.waiting_size)

    duration_line = f"{duration} сек" if duration else "определим после загрузки"
    await message.answer(
        "✅ Видео принято.\n"
        f"📦 Размер: <b>{human_size(file_size)}</b>\n"
        f"⏱ Длительность: <b>{duration_line}</b>\n\n"
        "Выбери целевой размер 👇",
        reply_markup=target_size_menu(current_mb),
    )


@router.message(CompressSG.waiting_video)
async def wrong_type(message: Message) -> None:
    await message.answer(
        "🤔 Это не видео. Пришли видео-сообщение, файл-документ с видео, "
        "гифку или кружочек."
    )


@router.callback_query(CompressSG.waiting_size, F.data.startswith("size:"))
async def got_size(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    target_mb = int(callback.data.split(":")[1])
    data = await state.get_data()

    if data["file_size"]:
        current_mb = data["file_size"] / (1024 * 1024)
        if target_mb >= current_mb:
            await callback.answer("Файл уже меньше целевого размера 🙂", show_alert=True)
            return

    await state.set_state(CompressSG.processing)
    await callback.message.edit_text(
        f"⏳ Сжимаю до {target_mb} МБ... Это может занять до минуты."
    )
    await callback.answer()

    src_dir = make_tmp_dir(settings.tmp_dir, callback.from_user.id, data["file_id"])
    src = src_dir / "input.mp4"
    dst = src_dir / "output.mp4"

    try:
        tg_file = await callback.bot.get_file(data["file_id"])
        await callback.bot.download_file(tg_file.file_path, destination=src)

        duration = data["duration"] or await probe_duration(src)
        await compress_to_size(src, dst, target_mb, duration)

        user = await get_or_create_user(
            session, callback.from_user.id, callback.from_user.username
        )
        is_unlimited = has_premium(user) or settings.is_admin(user.user_id)
        if not is_unlimited:
            await increment_compressions(session, user)

        await log_usage(session, callback.from_user.id, "compress")

        left_text = format_left_text(user, "compress")

        new_size = dst.stat().st_size
        if data["file_size"]:
            saved_pct = (1 - new_size / data["file_size"]) * 100
            was_line = f"Было: {human_size(data['file_size'])}\n"
            saved_line = f"Сжато на <b>{saved_pct:.0f}%</b>"
        else:
            was_line = ""
            saved_line = ""

        await callback.message.edit_text("📤 Отправляю результат...")
        await callback.message.answer_video(
            FSInputFile(dst, filename="compressed.mp4"),
            caption=(
                "✅ <b>Готово!</b>\n"
                f"{was_line}"
                f"Стало: <b>{human_size(new_size)}</b>\n"
                f"{saved_line}"
            ),
        )
        await callback.message.edit_text(
            f"✅ Готово! Осталось бесплатных сжатий сегодня: <b>{left_text}</b>"
        )
    except FFmpegError as e:
        await callback.message.edit_text(
            "😔 Не удалось сжать видео. Попробуй другой файл.\n"
            f"<code>{e}</code>"
        )
    except Exception:
        await callback.message.edit_text(
            "😔 Что-то пошло не так. Попробуй ещё раз позже."
        )
        raise
    finally:
        await state.clear()
        shutil.rmtree(src_dir, ignore_errors=True)
