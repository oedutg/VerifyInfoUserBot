import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from app.ping import probe, render, duration, ping

class PingTests(unittest.IsolatedAsyncioTestCase):
    async def test_probe_success(self):
        ok,ms,result=await probe(AsyncMock(return_value=123))
        self.assertTrue(ok)
        self.assertEqual(result,123)
        self.assertGreaterEqual(ms,0)
    async def test_probe_failure(self):
        ok,ms,result=await probe(AsyncMock(side_effect=RuntimeError("secret")))
        self.assertFalse(ok)
        self.assertIsNone(result)
    def test_duration(self):
        self.assertEqual(duration(90061),"1d 01h 01m 01s")
    def test_render(self):
        db={"groups":23,"active_groups":9,"users":20,"changes":4,"legacy_profiles":2274,"legacy_changes":2062,"last_seen":None}
        info=SimpleNamespace(url="http://127.0.0.1:8080/webhook",allowed_updates=["message"],pending_update_count=0,max_connections=200)
        result=render("pt",(True,12,None),(True,3,db),(True,4,info),info.url,20,60)
        self.assertIn("9/23",result)
        self.assertIn("2274",result)
        self.assertIn("200",result)
        self.assertNotIn(info.url,result)
    def test_failed_webhook(self):
        text=render("pt",(False,5,None),(False,5,None),(False,5,None),"url",5,10)
        self.assertIn("Indisponível",text)
    async def test_group_does_not_query(self):
        m=SimpleNamespace(from_user=SimpleNamespace(id=1,is_bot=False),sender_chat=None,chat=SimpleNamespace(type="group",id=-1),answer=AsyncMock())
        bot=SimpleNamespace(get_me=AsyncMock(),get_webhook_info=AsyncMock())
        await ping(m,bot,None,None)
        m.answer.assert_awaited_once()
        bot.get_me.assert_not_awaited()
