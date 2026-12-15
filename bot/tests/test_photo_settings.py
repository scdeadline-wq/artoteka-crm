from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx

from bot.handlers.add import receive_photo, WAIT_VOICE
from bot.services.crm import crm


class PhotoSettingsTest(IsolatedAsyncioTestCase):
    async def test_photo_alerts(self):
        request = httpx.Request("POST", "https://example.org/artworks/analyze-image/")
        for code, body, alert in [
            (403, b'{"detail":"Admin only"}', True),
            (403, b"Forbidden", True),
            (502, b"Bad Gateway", True),
            (200, b'{"suggested":{}}', False),
            (403, '{"detail":"AI-распознавание выключено в настройках"}'.encode(), False),
        ]:
            with self.subTest(code=code, body=body):
                message = AsyncMock()
                file = AsyncMock()
                file.download_to_memory.side_effect = lambda buf: buf.write(b"photo")
                message.photo = [SimpleNamespace(get_file=AsyncMock(return_value=file))]
                ctx = SimpleNamespace(user_data={})
                response = httpx.Response(code, content=body, request=request)
                with patch.object(crm, "_request", return_value=response), patch(
                    "bot.handlers.add.alerts.report"
                ) as report, patch("logging.Logger.warning"):
                    result = await receive_photo(SimpleNamespace(message=message), ctx)
                self.assertEqual(result, WAIT_VOICE)
                self.assertEqual(ctx.user_data["add_state"]["image_bytes"], b"photo")
                self.assertEqual(report.call_count, int(alert))
                self.assertIn("напиши текстом", message.reply_text.return_value.edit_text.call_args.args[0])
