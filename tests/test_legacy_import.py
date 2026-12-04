import json
import tempfile
import unittest
from pathlib import Path
from app.legacy_import import load

class LegacyImportTest(unittest.TestCase):
    def test_conversion(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            data={
                "users":[{"userId":123,"firstName":"A","lastName":"","username":"a","updatedAt":100,"lang":"pt"}],
                "history":[{"id":idx,"userId":123,"field":field,"beforeVal":"x","afterVal":"y","changedAt":100} for idx,field in enumerate(("Photo","Foto","First name","Username","Nome","Sobrenome","Last name","Nombre"),1)],
                "groups":[{"chatId":-100123,"lang":"es"}],
            }
            for name,rows in data.items():
                (folder/(name+".json")).write_text(json.dumps(rows))
            users,changes,groups=load(folder)
            self.assertEqual(len(changes),8)
            self.assertEqual(changes[1][2:5],("photo","present","updated"))
            self.assertEqual(changes[8][2],"first_name")
            self.assertEqual(users[123][-1],"pt")
            self.assertEqual(groups[-100123],(-100123,"es"))
            data["history"].append(data["history"][0])
            (folder/"history.json").write_text(json.dumps(data["history"]))
            with self.assertRaises(ValueError):
                load(folder)
