import unittest
from string import Formatter
from app.i18n import MESSAGES,tr
from app.config import parse_admin_ids

class TestTranslations(unittest.TestCase):
    def test_complete(self):
        reference=MESSAGES["pt"]
        for lang,strings in MESSAGES.items():
            self.assertEqual(set(reference),set(strings))
            for key,value in strings.items():
                fields=lambda s: {field for _,field,_,_ in Formatter().parse(s) if field}
                self.assertEqual(fields(reference[key]),fields(value),(lang,key))
    def test_admin_ids(self):
        self.assertEqual(parse_admin_ids("123, 456"),{123,456})
        self.assertFalse(parse_admin_ids(""))
        for invalid in ["@name","0","-1","1,","9223372036854775808"]:
            with self.assertRaises(ValueError): parse_admin_ids(invalid)
