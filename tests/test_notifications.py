import unittest
from datetime import datetime,timezone
from app.notifications import change_text

class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.when=datetime(2026,12,4,11,30,tzinfo=timezone.utc)
    def test_legacy_layout(self):
        text=change_text("pt","Gabriel",123,[("first_name","Gabriel","Gabriel Henrique"),("username","old","new")],self.when)
        self.assertEqual(text,"🚨 <b>Alteração de perfil detectada</b>\n\n👤 Usuário: <b>Gabriel</b>\n🆔 ID: <code>123</code>\n\n<b>Alterações detectadas:</b>\n\n🖊 <b>Nome</b>\n🕒 04/12/2026 11:30:00 UTC\nAnterior: Gabriel\nAtual: Gabriel Henrique\n\n🖊 <b>Username</b>\n🕒 04/12/2026 11:30:00 UTC\nAnterior: old\nAtual: new")
    def test_escape_and_empty(self):
        text=change_text("en","<x>",123,[("last_name","", "& <b>")],self.when)
        self.assertIn("&lt;x&gt;",text)
        self.assertIn("Previous: —",text)
        self.assertIn("Current: &amp; &lt;b&gt;",text)
    def test_photo(self):
        text=change_text("es","Test",123,[("photo","present","updated")],self.when)
        self.assertIn("Anterior: 📷",text)
        self.assertIn("Actual: Foto actualizada",text)
