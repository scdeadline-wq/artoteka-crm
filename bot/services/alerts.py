"""Короткие уведомления о сбоях. Текст исключений остаётся вне Telegram."""
import asyncio
import logging
import secrets
import time
from datetime import datetime, timezone, timedelta

import httpx

from bot.config import settings

log = logging.getLogger(__name__)
_app = None
_recent = {}
_MSK = timezone(timedelta(hours=3))


def setup(app):
    global _app
    _app = app
    if not _recipient():
        log.warning("Уведомления об ошибках отключены: не задан чат деплоя или администратор")


def _recipient():
    raw = settings.deploy_notify_chat_id.strip() or settings.admin_telegram_ids.split(",")[0].strip()
    try:
        return int(raw) or None
    except ValueError:
        return None


async def _send(bot, chat_id, message):
    try:
        await asyncio.wait_for(bot.send_message(chat_id=chat_id, text=message), timeout=10)
    except Exception as exc:
        # Нельзя повторно запускать глобальный обработчик из-за сбоя самой доставки.
        log.warning("Не доставлено уведомление: %s", type(exc).__name__)


def report(stage: str, error: Exception | None = None):
    """stage — статическая подпись операции, никогда не ввод пользователя."""
    reason = type(error).__name__ if error else "Нет данных для разбора"
    if isinstance(error, httpx.HTTPStatusError):
        reason = f"HTTP {error.response.status_code}"
    elif isinstance(error, httpx.TimeoutException):
        reason = "Таймаут"
    now = time.monotonic()
    key = (stage, reason)
    previous = _recent.get(key)
    if previous and now - previous[0] < 300:
        log.warning("Повтор сбоя %s: %s, %s", previous[1], stage, reason)
        return
    ref = secrets.token_hex(4)
    _recent[key] = (now, ref)
    log.warning("Сбой %s: %s, %s", ref, stage, reason)
    chat = _recipient()
    if _app is None or not chat:
        return
    stamp = datetime.now(_MSK).strftime("%d.%m %H:%M")
    message = f"⚠️ Артотека · {stamp} МСК\n{stage} — {reason}\nКод для поиска в логах: {ref}"
    _app.create_task(_send(_app.bot, chat, message))
