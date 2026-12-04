import unittest
from types import SimpleNamespace
from app.subscription import parse_subscription,is_member

class SubscriptionTest(unittest.TestCase):
    def test_disabled(self):
        self.assertIsNone(parse_subscription(""))
    def test_public(self):
        s=parse_subscription("@channel_example")
        self.assertEqual(s.channel,"@channel_example")
        self.assertEqual(s.url,"https://t.me/channel_example")
    def test_private(self):
        s=parse_subscription("-1001234567890","https://t.me/+example")
        self.assertEqual(s.channel,-1001234567890)
    def test_invalid(self):
        for channel,url in [("abc",""),("-1001234567890",""),("@example","https://example.com"),("","https://t.me/example")]:
            with self.assertRaises(ValueError): parse_subscription(channel,url)
    def test_membership(self):
        for status in ("member","administrator","creator"):
            self.assertTrue(is_member(SimpleNamespace(status=status)))
        for status in ("left","kicked"):
            self.assertFalse(is_member(SimpleNamespace(status=status)))
        self.assertTrue(is_member(SimpleNamespace(status="restricted",is_member=True)))
        self.assertFalse(is_member(SimpleNamespace(status="restricted",is_member=False)))
