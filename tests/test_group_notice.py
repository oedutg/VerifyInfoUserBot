import unittest
from unittest.mock import AsyncMock, MagicMock
from types import SimpleNamespace
from app.handlers import group_notice

class GroupNoticeTests(unittest.IsolatedAsyncioTestCase):
    def setup_pool(self,row):
        c=MagicMock()
        c.fetchrow=AsyncMock(return_value=row)
        c.execute=AsyncMock()
        pool=MagicMock()
        pool.acquire.return_value.__aenter__.return_value=c
        bot=MagicMock()
        bot.me=AsyncMock(return_value=SimpleNamespace(username="example_bot"))
        bot.send_message=AsyncMock()
        return pool,c,bot
    async def test_already_confirmed_no_send(self):
        pool,c,bot=self.setup_pool(None)
        await group_notice(pool,bot,-100123,"pt")
        bot.send_message.assert_not_awaited()
        c.execute.assert_not_awaited()
    async def test_confirm_by_generation_not_membership_update(self):
        pool,c,bot=self.setup_pool({"lang":"pt","notice_generation":2,"notice_attempt_at":123})
        await group_notice(pool,bot,-100123,"pt")
        bot.send_message.assert_awaited_once()
        c.execute.assert_awaited_once()
        sql,*args=c.execute.call_args.args
        self.assertIn("notice_generation=$2",sql)
        self.assertNotIn("membership_update",sql)
        self.assertEqual(args,[-100123,2,123])
