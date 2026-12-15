"""Whitelist-проверка для всех handlers."""
import logging
from functools import wraps

from telegram import Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

from bot.config import settings
from bot.services import alerts
from bot.services.crm import crm


def is_admin(update: Update) -> bool:
    """Админ = из ADMIN_TELEGRAM_IDS. Видит закупку, может удалять."""
    user = update.effective_user
    return bool(user and user.id in settings.admin_ids)


async def check_access(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Группа -1 проверяет каждый шаг диалога, включая старые кнопки."""
    user = update.effective_user
    if not user:
        raise ApplicationHandlerStop
    try:
        if await crm.telegram_allowed(user.id):
            context.allowed_telegram_id = user.id
            return
        text = f"Нет доступа. Сообщи администратору свой Telegram ID: {user.id}"
    except Exception as exc:
        alerts.report("Проверка доступа CRM", exc)
        # Ошибка API не должна открывать доступ или пропускать обработчики.
        logging.getLogger(__name__).exception("Не удалось проверить доступ Telegram")
        text = "Не удалось проверить доступ. Попробуйте позже."
    try:
        if update.callback_query:
            await update.callback_query.answer(text, show_alert=True)
        elif update.message:
            await update.message.reply_text(text)
    finally:
        raise ApplicationHandlerStop


def require_whitelist(handler):
    """Используем результат проверки только в контексте текущего обновления."""
    @wraps(handler)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or getattr(context, "allowed_telegram_id", None) != user.id:
            raise ApplicationHandlerStop
        return await handler(update, context)

    return wrapper


def require_admin(handler):
    """Декоратор: пропускает handler только для admin-ов из ADMIN_TELEGRAM_IDS."""
    @wraps(handler)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_admin(update):
            if update.message:
                await update.message.reply_text("Эта команда доступна только администратору.")
            elif update.callback_query:
                await update.callback_query.answer("Только для администратора", show_alert=True)
            return
        return await handler(update, context)

    return wrapper
