import unittest
from app.features import group_controls,L
from app.backup import secure_dir
import tempfile
from pathlib import Path

class FeatureTests(unittest.TestCase):
    def test_controls(self):
        for lang in L:
            _,keys=group_controls(lang,{"alert_fields":["username"],"broadcast_opt_in":False})
            buttons=[b for row in keys.inline_keyboard for b in row]
            self.assertEqual(len(buttons),6)
            self.assertEqual(sum(b.style=="success" for b in buttons),1)
    def test_private_backup_dir(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"backup"
            self.assertEqual(secure_dir(p),p)
            p.chmod(0o755)
            with self.assertRaises(ValueError): secure_dir(p)
