import unittest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace
from app.handlers import group_notice, group_activation, membership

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

    async def test_concurrent_notice_waits_for_first_send(self):
        pool,c,bot=self.setup_pool(None)
        c.fetchrow.side_effect=[{"lang":"pt","notice_generation":2,"notice_attempt_at":123},None]
        entered=asyncio.Event()
        release=asyncio.Event()
        async def send(*args,**kwargs):
            entered.set()
            await release.wait()
        bot.send_message.side_effect=send
        first=asyncio.create_task(group_notice(pool,bot,-100321,"pt"))
        await entered.wait()
        second=asyncio.create_task(group_notice(pool,bot,-100321,"pt"))
        try:
            await asyncio.sleep(0)
            self.assertFalse(second.done())
            self.assertEqual(c.fetchrow.await_count,1)
        finally:
            release.set()
            await asyncio.gather(first,second)
        bot.send_message.assert_awaited_once()
        self.assertEqual(c.fetchrow.await_count,2)

    async def test_group_discovery_before_handler_even_for_command(self):
        pool,c,bot=self.setup_pool(None)
        event=SimpleNamespace(chat=SimpleNamespace(type="supergroup",id=-100123),
            from_user=SimpleNamespace(language_code="pt"),text="/help")
        data={"pool":pool,"bot":bot}
        handler=AsyncMock(return_value="ok")
        with patch("app.handlers.ensure_group",new_callable=AsyncMock) as ensure:
            async def dispatch(*args):
                ensure.assert_awaited_once_with(pool,bot,-100123,"pt")
                return "ok"
            handler.side_effect=dispatch
            self.assertEqual(await group_activation(handler,event,data),"ok")
        handler.assert_awaited_once_with(event,data)

    async def test_private_message_does_not_register_group(self):
        event=SimpleNamespace(chat=SimpleNamespace(type="private"))
        handler=AsyncMock()
        with patch("app.handlers.ensure_group",new_callable=AsyncMock) as ensure:
            await group_activation(handler,event,{})
            ensure.assert_not_awaited()

    async def test_bot_added_sends_notice_without_user_message(self):
        pool,c,bot=self.setup_pool(None)
        event=SimpleNamespace(chat=SimpleNamespace(type="supergroup",id=-100123),
            from_user=SimpleNamespace(language_code="pt"),
            new_chat_member=SimpleNamespace(status="member"))
        with patch("app.handlers.group_notice",new_callable=AsyncMock) as notice, patch("app.handlers.sync_group",new_callable=AsyncMock):
            await membership(event,pool,SimpleNamespace(update_id=100),bot)
            notice.assert_awaited_once_with(pool,bot,-100123,"pt")
        c.execute.assert_awaited_once()
