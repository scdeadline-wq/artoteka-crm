import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx

from bot.services import alerts


class AlertsTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.tasks = []
        self.send = AsyncMock()
        app = SimpleNamespace(bot=SimpleNamespace(send_message=self.send),
                              create_task=lambda coro: self.tasks.append(asyncio.create_task(coro)))
        self.enterContext(patch.multiple(alerts, _app=app, _recent={}))
        self.enterContext(patch.multiple(alerts.settings, deploy_notify_chat_id="-123",
                                         admin_telegram_ids="42,43", allowed_telegram_ids="99"))

    async def test_error_is_redacted_and_grouped(self):
        request = httpx.Request("GET", "https://example.org/private")
        error = httpx.HTTPStatusError("SECRET", request=request, response=httpx.Response(404))
        with self.assertLogs(alerts.log) as records:
            alerts.report("Разбор текста", error)
            alerts.report("Разбор текста", error)
        await asyncio.gather(*self.tasks)
        self.send.assert_awaited_once()
        sent = self.send.await_args.kwargs
        self.assertEqual(sent["chat_id"], -123)
        self.assertIn("HTTP 404", sent["text"])
        self.assertNotIn("SECRET", sent["text"])
        self.assertNotIn("private", sent["text"])
        self.assertIn(sent["text"][-8:], records.output[0])

    async def test_only_admin_fallback(self):
        alerts.settings.deploy_notify_chat_id = ""
        self.assertEqual(alerts._recipient(), 42)
        alerts.settings.admin_telegram_ids = ""
        self.assertIsNone(alerts._recipient())

    async def test_delivery_failure_and_cooldown(self):
        self.send.side_effect = RuntimeError("SECRET")
        with self.assertLogs(alerts.log) as records:
            alerts.report("Фото")
            with patch.object(alerts, "time") as clock:
                clock.monotonic.return_value = alerts._recent[("Фото", "Нет данных для разбора")][0] + 301
                alerts.report("Фото")
            await asyncio.gather(*self.tasks)
        self.assertEqual(self.send.await_count, 2)
        self.assertNotIn("SECRET", str(records.output))
