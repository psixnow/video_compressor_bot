from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Payment, User, UsageLog

from sqlalchemy import func, select


async def get_or_create_user(
    session: AsyncSession, user_id: int, username: str | None
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        user = User(user_id=user_id, username=username)
        session.add(user)
        await session.commit()
        await session.refresh(user)
    elif username and user.username != username:
        user.username = username
        await session.commit()
    return user


def has_premium(user: User) -> bool:
    return user.premium_until is not None and user.premium_until > datetime.utcnow()


async def reset_daily_if_needed(session: AsyncSession, user: User) -> None:
    today = date.today()
    if user.last_reset_date != today:
        user.daily_compressions = 0
        user.daily_audio = 0
        user.last_reset_date = today
        await session.commit()


async def increment_compressions(session: AsyncSession, user: User) -> None:
    user.daily_compressions += 1
    await session.commit()


async def increment_audio(session: AsyncSession, user: User) -> None:
    user.daily_audio += 1
    await session.commit()

async def record_payment_and_activate(
    session: AsyncSession,
    user_id: int,
    charge_id: str,
    amount: int,
    days: int = 30,
) -> bool:
    """
    Идемпотентно записывает платёж и продлевает Premium.
    Возвращает True, если платёж новый, и False, если уже обработан.
    """
    existing = await session.get(Payment, charge_id)
    if existing is not None:
        return False

    payment = Payment(charge_id=charge_id, user_id=user_id, amount=amount)
    session.add(payment)

    user = await session.get(User, user_id)
    if user is not None:
        now = datetime.utcnow()
        base = user.premium_until if (user.premium_until and user.premium_until > now) else now
        user.premium_until = base + timedelta(days=days)

    await session.commit()
    return True

async def log_usage(session: AsyncSession, user_id: int, kind: str) -> None:
    session.add(UsageLog(user_id=user_id, kind=kind))
    await session.commit()


async def get_admin_stats(session: AsyncSession) -> dict:
    total_users = await session.scalar(select(func.count(User.user_id)))
    today_start = datetime.combine(date.today(), datetime.min.time())
    new_today = await session.scalar(
        select(func.count(User.user_id)).where(User.created_at >= today_start)
    )
    now = datetime.utcnow()
    active_premium = await session.scalar(
        select(func.count(User.user_id)).where(User.premium_until > now)
    )
    total_compressions = await session.scalar(
        select(func.count(UsageLog.id)).where(UsageLog.kind == "compress")
    )
    total_audio = await session.scalar(
        select(func.count(UsageLog.id)).where(UsageLog.kind == "audio")
    )
    payments_count = await session.scalar(select(func.count(Payment.charge_id)))
    total_stars = await session.scalar(select(func.coalesce(func.sum(Payment.amount), 0)))

    return {
        "total_users": total_users or 0,
        "new_today": new_today or 0,
        "active_premium": active_premium or 0,
        "total_compressions": total_compressions or 0,
        "total_audio": total_audio or 0,
        "payments_count": payments_count or 0,
        "total_stars": total_stars or 0,
    }


async def get_recent_users(session: AsyncSession, limit: int = 10) -> list[User]:
    result = await session.execute(
        select(User).order_by(User.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def find_user_by_id_or_username(
    session: AsyncSession, query: str
) -> User | None:
    query = query.strip().lstrip("@")
    if query.isdigit():
        return await session.get(User, int(query))
    result = await session.execute(
        select(User).where(User.username == query)
    )
    return result.scalar_one_or_none()


async def grant_premium(
    session: AsyncSession, user_id: int, days: int
) -> User | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    now = datetime.utcnow()
    base = user.premium_until if (user.premium_until and user.premium_until > now) else now
    user.premium_until = base + timedelta(days=days)
    await session.commit()
    await session.refresh(user)
    return user


async def revoke_premium(session: AsyncSession, user_id: int) -> User | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    user.premium_until = None
    await session.commit()
    await session.refresh(user)
    return user


async def get_recent_payments(session: AsyncSession, limit: int = 10) -> list[Payment]:
    result = await session.execute(
        select(Payment).order_by(Payment.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())
