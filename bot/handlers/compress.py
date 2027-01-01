import shutil

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.db.repo import get_or_create_user, increment_compressions, has_premium
from bot.keyboards.menus import cancel_menu, target_size_menu
from bot.services.limits import check_limit, limit_exceeded_text, format_left_text
from bot.services.video import FFmpegError, compress_to_size, probe_duration
from bot.utils.files import human_size, make_tmp_dir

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
        "Отправь файл как <b>видео</b> (не как документ), "
        "чтобы я мог его обработать.\n\n"
        f"⚠️ Лимит: до {settings.max_download_mb} МБ.\n"
        f"🎁 Осталось бесплатных сжатий сегодня: <b>{left_text}</b>"
        f"{premium_line}",
        reply_markup=cancel_menu(),
    )
    await callback.answer()


@router.message(CompressSG.waiting_video, F.video)
async def got_video(message: Message, state: FSMContext) -> None:
    video = message.video
    if video.file_size and video.file_size > settings.max_download_mb * 1024 * 1024:
        await message.answer(
            f"😕 Файл слишком большой: {human_size(video.file_size)}. "
            f"Пока принимаю до {settings.max_download_mb} МБ."
        )
        return

    await state.update_data(
        file_id=video.file_id,
        file_size=video.file_size or 0,
        duration=video.duration or 0,
        width=video.width,
        height=video.height,
    )
    await state.set_state(CompressSG.waiting_size)
    await message.answer(
        "✅ Видео принято.\n"
        f"📦 Размер: <b>{human_size(video.file_size or 0)}</b>\n"
        f"⏱ Длительность: <b>{video.duration} сек</b>\n\n"
        "Выбери целевой размер 👇",
        reply_markup=target_size_menu(),
    )


@router.message(CompressSG.waiting_video)
async def wrong_type(message: Message) -> None:
    await message.answer(
        "🤔 Это не видео. Пришли видео как <b>видео-сообщение</b> или файл-видео."
    )


@router.callback_query(CompressSG.waiting_size, F.data.startswith("size:"))
async def got_size(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    target_mb = int(callback.data.split(":")[1])
    data = await state.get_data()
    current_mb = data["file_size"] / (1024 * 1024)

    if target_mb >= current_mb:
        await callback.answer(
            "Файл уже меньше целевого размера 🙂", show_alert=True
        )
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

        # Списываем лимит сразу после успешного сжатия
        user = await get_or_create_user(
            session, callback.from_user.id, callback.from_user.username
        )
        # Премиум-пользователям не списываем дневной лимит
        if not has_premium(user):
            await increment_compressions(session, user)

        left_text = format_left_text(user, "compress")

        new_size = dst.stat().st_size
        saved_pct = (1 - new_size / data["file_size"]) * 100

        await callback.message.edit_text("📤 Отправляю результат...")
        await callback.message.answer_video(
            FSInputFile(dst, filename="compressed.mp4"),
            caption=(
                f"✅ <b>Готово!</b>\n"
                f"Было: {human_size(data['file_size'])}\n"
                f"Стало: <b>{human_size(new_size)}</b>\n"
                f"Сжато на <b>{saved_pct:.0f}%</b>"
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