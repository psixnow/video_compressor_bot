from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from bot.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.database_url, echo=False)
session_pool = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    from bot.db import models  # noqa: F401  — чтобы модели зарегистрировались
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)