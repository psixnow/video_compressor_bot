from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Payment, User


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