import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from app.db import observe
from app.notifications import change_text

class ObserveTests(unittest.IsolatedAsyncioTestCase):
    def setup_pool(self, alerts=True, local=True, baseline=True, same=False):
        c=MagicMock()
        c.execute=AsyncMock()
        c.executemany=AsyncMock()
        c.fetchval=AsyncMock(return_value=False)
        row={"active":True,"seen_at":100,"last_update":10,"last_alert":10**12,
             "first_name":"Eduardo","last_name":"-","username":"example"}
        latest=dict(row)
        if same: latest["last_name"]=""
        c.fetchrow=AsyncMock(side_effect=[
            {"enabled":True,"notice_sent":True,"alerts":alerts,"lang":"pt","alert_fields":["first_name","last_name","username","photo"]},
            row if local else None,latest if baseline else None,
        ])
        pool=MagicMock()
        pool.acquire.return_value.__aenter__.return_value=c
        return pool,c
    def user(self):
        return SimpleNamespace(id=123,first_name="Eduardo",last_name=None,username="example")
    async def test_change_with_recent_alert(self):
        pool,c=self.setup_pool()
        self.assertEqual(await observe(pool,-100123,self.user(),11,100),("pt",[("last_name","-","")]))
        c.executemany.assert_awaited_once()
    async def test_duplicate_update(self):
        pool,c=self.setup_pool()
        self.assertIsNone(await observe(pool,-100123,self.user(),10,100))
        c.executemany.assert_not_awaited()
    async def test_alerts_disabled_still_records(self):
        pool,c=self.setup_pool(alerts=False)
        self.assertIsNone(await observe(pool,-100123,self.user(),11,100))
        c.executemany.assert_awaited_once()
    async def test_new_group_detects_change_with_previous_value(self):
        pool,c=self.setup_pool(local=False)
        result=await observe(pool,-100999,self.user(),11,100)
        self.assertEqual(result,("pt",[("last_name","-","")]))
        self.assertEqual(c.executemany.call_args.args[1][0][3],"-")
        self.assertIn("⬅️ -",change_text("pt","Eduardo",123,result[1],100))
    def test_old_redacted_payload_omits_before_line(self):
        text=change_text("pt","Eduardo",123,[("last_name",None,"Teste")],100)
        self.assertNotIn("⬅️",text)
        self.assertIn("➡️ Teste",text)
    async def test_other_group_same_state_not_repeated(self):
        pool,c=self.setup_pool(same=True)
        self.assertIsNone(await observe(pool,-100999,self.user(),11,100))
        c.executemany.assert_not_awaited()
    async def test_first_observation_no_alert(self):
        pool,c=self.setup_pool(local=False,baseline=False)
        self.assertIsNone(await observe(pool,-100999,self.user(),11,100))
        c.executemany.assert_not_awaited()
