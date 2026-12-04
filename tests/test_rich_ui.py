import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from app.rich_ui import rich_html, editable_menu, answer_menu, edit_menu
from app.ui import home, privacy_keys
from app.i18n import tr
from aiogram.exceptions import TelegramBadRequest

class RichUiTests(unittest.IsolatedAsyncioTestCase):
    def test_home_format(self):
        for lang in ("pt","en","es"):
            html=rich_html(tr(lang,"home"))
            self.assertIn("<h2>",html)
            self.assertIn("<hr/>",html)
            self.assertIn("<ul>",html)
    def test_support_and_styles(self):
        with patch.dict("os.environ",{"SUPPORT_URL":"","MINI_APP_URL":"https://example.com"}):
            for lang in ("pt","en","es"):
                buttons=[b for row in home(lang,"VerifyInfoUserBot").inline_keyboard for b in row]
                self.assertEqual(buttons[0].style,"success")
                self.assertEqual(buttons[1].style,"primary")
                self.assertEqual(buttons[-1].url,"https://t.me/oedutg")
                self.assertFalse(any(b.web_app for b in buttons))
                self.assertEqual(privacy_keys(lang).inline_keyboard[0][0].url,"https://t.me/oedutg")
    def test_rich_editable(self):
        self.assertTrue(editable_menu(SimpleNamespace(text=None,rich_message=object())))
        self.assertFalse(editable_menu(SimpleNamespace(text=None,rich_message=None)))
    async def test_rich_send(self):
        m=SimpleNamespace(answer_rich=AsyncMock(),answer=AsyncMock())
        await answer_menu(m,"<b>Title</b>\n\nText")
        self.assertIn("<h2>Title</h2>",m.answer_rich.call_args.args[0].html)
        m.answer.assert_not_awaited()
    async def test_fallback(self):
        m=SimpleNamespace(answer_rich=AsyncMock(side_effect=TelegramBadRequest(method=None,message="unsupported rich message")),answer=AsyncMock())
        await answer_menu(m,"Text")
        m.answer.assert_awaited_once()
    async def test_rich_edit(self):
        m=SimpleNamespace(edit_text=AsyncMock())
        await edit_menu(m,"<b>Title</b>","keys")
        self.assertIn("<h2>Title</h2>",m.edit_text.call_args.kwargs["rich_message"].html)
