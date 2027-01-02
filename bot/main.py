import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web

from bot.config import settings
from bot.db.base import init_db, session_pool
from bot.handlers import admin, compress, extract_audio, premium, start
from bot.middlewares.db import DbSessionMiddleware


async def start_health_server() -> web.AppRunner:
    port = int(os.environ.get("PORT", "10000"))

    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text="OK"))
    app.router.add_get("/healthz", lambda _: web.Response(text="OK"))

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Health server started on 0.0.0.0:%s", port)
    return runner


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    Path(settings.tmp_dir).mkdir(parents=True, exist_ok=True)

    await init_db()

    health_runner = await start_health_server()

    session = AiohttpSession(
        api=TelegramAPIServer.from_base(settings.local_api_url, is_local=False),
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
    dp.include_router(admin.router)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        await health_runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
