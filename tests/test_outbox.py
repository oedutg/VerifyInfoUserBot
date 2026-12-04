import unittest
from unittest.mock import AsyncMock
from app.outbox import selected, enqueue

class OutboxTests(unittest.IsolatedAsyncioTestCase):
    def test_filter(self):
        changes=[("first_name","A","B"),("username","x","y")]
        self.assertEqual(selected(changes,{"alerts":True,"alert_fields":["username"]}),[changes[1]])
        self.assertEqual(selected(changes,{"alerts":False,"alert_fields":["username"]}),[])
    async def test_enqueue(self):
        c=AsyncMock()
        await enqueue(c,-100,1,"A",[],100)
        c.execute.assert_not_awaited()
        await enqueue(c,-100,1,"A",[("first_name","A","B")],100)
        c.execute.assert_awaited_once()
