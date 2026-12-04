import unittest
from datetime import datetime, timezone
from app.dates import format_date

class DateTests(unittest.TestCase):
    def test_december(self):
        when = datetime(2026,12,4,11,30,tzinfo=timezone.utc)
        self.assertEqual(format_date(when,"pt"),"04/12/2026 08:30:00 (UTC-03:00)")
        self.assertEqual(format_date(when,"en"),"12/04/2026 06:30:00 (UTC-05:00)")
        self.assertEqual(format_date(when,"es"),"04/12/2026 12:30:00 (UTC+01:00)")
        self.assertEqual(format_date(when.timestamp(),"pt"),format_date(when,"pt"))
    def test_summer_and_day_rollover(self):
        when = datetime(2026,7,1,1,0,tzinfo=timezone.utc)
        self.assertEqual(format_date(when,"en"),"06/30/2026 21:00:00 (UTC-04:00)")
        self.assertEqual(format_date(when,"es"),"01/07/2026 03:00:00 (UTC+02:00)")
        self.assertEqual(format_date(when,"pt"),"30/06/2026 22:00:00 (UTC-03:00)")
    def test_naive_is_utc(self):
        when = datetime(2026,12,4,11,30)
        self.assertEqual(format_date(when,"pt-BR"),"04/12/2026 08:30:00 (UTC-03:00)")
