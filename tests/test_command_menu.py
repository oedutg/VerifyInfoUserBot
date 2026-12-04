import unittest
from unittest.mock import AsyncMock,patch
from app.command_menu import CATALOG,PRIVATE,GROUP,GROUP_ADMIN,OWNER,commands,help_text,sync_private,sync_group

class CommandMenuTests(unittest.IsolatedAsyncioTestCase):
    def test_localized_catalog(self):
        for lang in ("pt","en","es"):
            for names in (PRIVATE,GROUP,GROUP_ADMIN,OWNER):
                result=commands(lang,names)
                self.assertEqual([b.command for b in result],list(names))
                self.assertTrue(all(1<=len(b.description)<=256 for b in result))
        self.assertNotEqual(commands("pt",PRIVATE)[0].description,commands("en",PRIVATE)[0].description)
    def test_permissions(self):
        self.assertNotIn("backup",PRIVATE)
        self.assertNotIn("backup",GROUP_ADMIN)
        self.assertNotIn("settings",GROUP)
        self.assertIn("settings",GROUP_ADMIN)
        self.assertNotIn("/backup",help_text("pt"))
        self.assertIn("/backup",help_text("pt",admin=True))
        self.assertIn("/settings",help_text("es",group=True,admin=True))
    async def test_scopes(self):
        bot=AsyncMock()
        with patch.dict("os.environ",{"ADMIN_IDS":"1"}):
            self.assertTrue(await sync_private(bot,1,"pt"))
        self.assertEqual(bot.set_my_commands.await_count,4)
        self.assertIn("backup",[c.command for c in bot.set_my_commands.call_args.kwargs["commands"]])
        bot.reset_mock()
        self.assertTrue(await sync_group(bot,-100123,"es"))
        self.assertEqual(bot.set_my_commands.await_count,8)
        self.assertEqual(bot.set_my_commands.call_args.kwargs["scope"].type,"chat_administrators")
