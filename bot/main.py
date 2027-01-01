import asyncio
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import settings
from bot.db.base import init_db, session_pool
from bot.handlers import compress, extract_audio, premium, start
from bot.middlewares.db import DbSessionMiddleware


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    Path(settings.tmp_dir).mkdir(parents=True, exist_ok=True)

    # Подключаемся к БД и создаём таблицы
    await init_db()

    # Сессия через локальный Bot API server (лимит до 2 ГБ)
    # timeout=3600 нужен, чтобы большие видео не обрывались по таймауту
    session = AiohttpSession(
        api=TelegramAPIServer.from_base(settings.local_api_url, is_local=True),
        timeout=3600,
    )

    bot = Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(DbSessionMiddleware(session_pool))

    dp.include_router(start.router)
    dp.include_router(compress.router)
    dp.include_router(extract_audio.router)
    dp.include_router(premium.router)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())