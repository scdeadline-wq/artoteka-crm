"""ArtSpace Telegram Bot — точка входа.

Тонкий клиент к ArtSpace CRM API. Все данные хранятся в общей БД CRM,
бот только проксирует команды через HTTP.
"""
import logging

from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes, TypeHandler

from bot.config import settings
from bot.handlers.auth import check_access
from bot.handlers.add import build_add_handler
from bot.handlers.client import build_client_handler
from bot.handlers.delete import build_delete_handlers
from bot.handlers.find import build_find_handler, build_status_handlers
from bot.handlers.results import build_results_handlers
from bot.handlers.search import build_search_handler
from bot.handlers.sold import build_sold_handler
from bot.handlers.start import help_cmd, start
from bot.services import alerts
from bot.services.crm import crm

logging.basicConfig(
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("artspace-bot")


COMMANDS = [
    BotCommand("add", "Добавить работу"),
    BotCommand("find", "Найти работу"),
    BotCommand("search", "Поиск по фильтрам"),
    BotCommand("sold", "Отметить продажу"),
    BotCommand("client", "Добавить клиента"),
    BotCommand("delete", "Удалить работу (admin)"),
    BotCommand("trash", "Корзина (admin)"),
    BotCommand("help", "Справка"),
]


async def _post_init(app: Application) -> None:
    alerts.setup(app)
    await app.bot.set_my_commands(COMMANDS)


async def _on_shutdown(app: Application) -> None:
    await crm.close()


async def _on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный error handler: логируем traceback и говорим пользователю, что что-то пошло не так."""
    alerts.report("Обработка сообщения" if isinstance(update, Update) else "Соединение с Telegram", context.error)
    logger.error("Необработанная ошибка в handler", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text("⚠️ Произошла ошибка, попробуйте ещё раз")
        except Exception:  # noqa: BLE001 — не даём error handler'у упасть самому
            logger.exception("Не смог отправить сообщение об ошибке пользователю")


def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан в окружении")
    if not settings.crm_user_email or not settings.crm_user_password:
        raise RuntimeError("CRM_USER_EMAIL/CRM_USER_PASSWORD не заданы")

    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        # Дефолтные 5с не хватало на загрузку фото с VPS (IPv6-маршрут до
        # Telegram медленный) — TimedOut на уже доставленном сообщении.
        .connect_timeout(10)
        .read_timeout(15)
        .write_timeout(30)
        .media_write_timeout(60)
        .post_init(_post_init)
        .post_shutdown(_on_shutdown)
        .build()
    )

    app.add_handler(TypeHandler(Update, check_access), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(build_add_handler())
    app.add_handler(build_find_handler())
    app.add_handler(build_search_handler())
    app.add_handler(build_sold_handler())
    app.add_handler(build_client_handler())
    for h in build_delete_handlers():
        app.add_handler(h)
    for h in build_status_handlers():
        app.add_handler(h)
    for h in build_results_handlers():
        app.add_handler(h)
    app.add_error_handler(_on_error)

    logger.info("Бот запущен. Доступ проверяется через CRM.")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
