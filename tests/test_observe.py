import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from app.db import observe

class ObserveTests(unittest.IsolatedAsyncioTestCase):
    def setup_pool(self, alerts=True):
        c=MagicMock()
        c.execute=AsyncMock()
        c.executemany=AsyncMock()
        c.fetchval=AsyncMock(return_value=False)
        c.fetchrow=AsyncMock(side_effect=[
            {"enabled":True,"notice_sent":True,"alerts":alerts,"lang":"pt","alert_fields":["first_name","last_name","username","photo"]},
            {"active":True,"seen_at":100,"last_update":10,"last_alert":10**12,
             "first_name":"Eduardo","last_name":"-","username":"example"},
        ])
        pool=MagicMock()
        pool.acquire.return_value.__aenter__.return_value=c
        return pool,c

    async def test_change_with_recent_alert(self):
        pool,c=self.setup_pool()
        user=SimpleNamespace(id=123,first_name="Eduardo",last_name=None,username="example")
        result=await observe(pool,-100123,user,11,100)
        self.assertEqual(result,("pt",[("last_name","-","")]))
        c.executemany.assert_awaited_once()

    async def test_duplicate_update(self):
        pool,c=self.setup_pool()
        user=SimpleNamespace(id=123,first_name="Eduardo",last_name=None,username="example")
        self.assertIsNone(await observe(pool,-100123,user,10,100))
        c.executemany.assert_not_awaited()

    async def test_alerts_disabled_still_records(self):
        pool,c=self.setup_pool(alerts=False)
        user=SimpleNamespace(id=123,first_name="Eduardo",last_name=None,username="example")
        self.assertIsNone(await observe(pool,-100123,user,11,100))
        c.executemany.assert_awaited_once()
