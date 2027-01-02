from aiogram import F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.db.repo import (
    get_or_create_user,
    has_premium,
    record_payment_and_activate,
)
from bot.keyboards.menus import main_menu

router = Router()

PREMIUM_STARS = 100
PREMIUM_DAYS = 30


@router.callback_query(F.data == "menu:premium")
async def show_premium(
    callback: CallbackQuery,
    session: AsyncSession,
) -> None:
    user = await get_or_create_user(
        session, callback.from_user.id, callback.from_user.username
    )
    is_admin = settings.is_admin(callback.from_user.id)

    if is_admin and not has_premium(user):
        text = (
            "👑 <b>Ты администратор</b>\n\n"
            "У тебя уже есть безлимитный доступ ко всем функциям бота "
            "без необходимости покупать Premium."
        )
        await callback.message.edit_text(text, reply_markup=main_menu(is_admin=True))
        await callback.answer()
        return

    if has_premium(user):
        until = (
            user.premium_until.strftime("%d.%m.%Y %H:%M")
            if user.premium_until
            else "—"
        )
        text = (
            "⭐ <b>У тебя уже активен Premium!</b>\n\n"
            f"Действует до: <b>{until}</b>\n"
            "Сжатие видео и извлечение аудио без ограничений."
        )
        await callback.message.edit_text(text, reply_markup=main_menu(is_admin=is_admin))
        await callback.answer()
        return

    text = (
        "⭐ <b>Premium на 30 дней</b>\n\n"
        "Что даёт подписка:\n"
        "• ♾ Безлимитное сжатие видео\n"
        "• ♾ Безлимитное извлечение аудио\n"
        "• Приоритетная обработка\n\n"
        f"Стоимость: <b>{PREMIUM_STARS} Stars</b> за {PREMIUM_DAYS} дней."
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⭐ Купить за {PREMIUM_STARS} Stars",
                    callback_data="buy:premium",
                )
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:back")],
        ]
    )

    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "buy:premium")
async def buy_premium(
    callback: CallbackQuery,
    session: AsyncSession,
) -> None:
    if settings.is_admin(callback.from_user.id):
        await callback.answer("У тебя безлимит как у админа 👑", show_alert=True)
        return

    user = await get_or_create_user(
        session, callback.from_user.id, callback.from_user.username
    )
    if has_premium(user):
        await callback.answer("У тебя уже активен Premium 🙂", show_alert=True)
        return

    await callback.bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Premium на {PREMIUM_DAYS} дней",
        description="Безлимитное сжатие видео и извлечение аудио в MP3.",
        payload=f"premium_{PREMIUM_DAYS}d",
        provider_token="",  # для XTR всегда пустая строка
        currency="XTR",
        prices=[
            LabeledPrice(
                label=f"Premium {PREMIUM_DAYS} дней",
                amount=PREMIUM_STARS,
            )
        ],
    )
    await callback.answer()


@router.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(
    message: Message,
    session: AsyncSession,
) -> None:
    sp = message.successful_payment
    if sp.currency != "XTR":
        return

    activated = await record_payment_and_activate(
        session=session,
        user_id=message.from_user.id,
        charge_id=sp.telegram_payment_charge_id,
        amount=sp.total_amount,
        days=PREMIUM_DAYS,
    )

    is_admin = settings.is_admin(message.from_user.id)

    if activated:
        await message.answer(
            "🎉 <b>Оплата прошла успешно!</b>\n\n"
            f"Premium активирован на <b>{PREMIUM_DAYS} дней</b>.\n"
            "Теперь лимиты на сжатие и аудио сняты ♾",
            reply_markup=main_menu(is_admin=is_admin),
        )
    else:
        await message.answer(
            "Платёж уже был обработан ранее 🙂",
            reply_markup=main_menu(is_admin=is_admin),
        )
