from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx

from bot.config import settings
from bot.handlers.add import CONFIRM, WAIT_VOICE, receive_text


class AddTextTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(settings, "ai_api_key", "test"))
        self.chat = self.enterContext(patch("bot.services.parser.llm.chat"))
        self.state = {"image_bytes": b"photo", "prefill": {"year": "2020"}}
        self.context = SimpleNamespace(user_data={"add_state": self.state})
        self.message = SimpleNamespace(reply_text=AsyncMock())

    async def send(self, text):
        self.message.text = text
        return await receive_text(SimpleNamespace(message=self.message), self.context)

    async def test_untitled(self):
        self.assertEqual(await self.send("Ростан Тавасиев, без названия"), CONFIRM)
        self.chat.assert_not_awaited()
        self.assertEqual(self.state["parsed"], {
            "artist_name": "Ростан Тавасиев", "title": "без названия", "year": "2020",
        })

    async def test_timeout_then_manual(self):
        self.chat.side_effect = httpx.ReadTimeout("timeout")
        self.assertEqual(await self.send("Иван Иванов, Весна, 2020"), WAIT_VOICE)
        self.assertNotIn("parsed", self.state)
        self.assertEqual(await self.send("Иван Иванов | Весна"), CONFIRM)
        self.chat.assert_awaited_once()
        self.assertEqual(self.state["image_bytes"], b"photo")
        self.assertEqual(self.state["parsed"]["title"], "Весна")

    async def test_invalid_response(self):
        for raw in ("null", "[]", "bad", "{}", '{"sale_price":"неизвестно"}'):
            with self.subTest(raw=raw):
                self.chat.return_value = raw
                self.assertEqual(await self.send("Весна"), WAIT_VOICE)
                self.assertNotIn("parsed", self.state)

    async def test_normal_ai(self):
        self.chat.return_value = '{"title":"Весна","year":2021,"sale_price":35000}'
        self.assertEqual(await self.send("Весна, 2021, 35 тысяч"), CONFIRM)
        self.assertEqual(self.state["parsed"]["year"], "2021")
        self.assertIn("35 000", self.message.reply_text.call_args.args[0])
