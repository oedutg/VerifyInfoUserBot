import unittest
from datetime import datetime,timezone
from app.notifications import change_text

class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.when=datetime(2026,12,4,11,30,tzinfo=timezone.utc)
    def test_legacy_layout(self):
        text=change_text("pt","Gabriel",123,[("first_name","Gabriel","Gabriel Henrique"),("username","old","new")],self.when,premium=False)
        self.assertEqual(text,"🚨 <b>Alteração de perfil detectada</b>\n\n👤 <b>Usuário:</b> <b>Gabriel</b>\n🆔 <b>ID:</b> <code>123</code>\n\n✏️ <b>O que mudou:</b>\n\n🖊 <b>Nome</b>\n🕒 04/12/2026 08:30:00\n⬅️ <b>Antes:</b> Gabriel\n➡️ <b>Depois:</b> Gabriel Henrique\n\n🖊 <b>Username</b>\n🕒 04/12/2026 08:30:00\n⬅️ <b>Antes:</b> old\n➡️ <b>Depois:</b> new")
    def test_escape_and_empty(self):
        text=change_text("en","<x>",123,[("last_name","", "& <b>")],self.when)
        self.assertIn("&lt;x&gt;",text)
        self.assertIn("⬅️ <b>Before:</b> —",text)
        self.assertIn("➡️ <b>After:</b> &amp; &lt;b&gt;",text)
    def test_photo(self):
        text=change_text("es","Test",123,[("photo","present","updated")],self.when)
        self.assertIn("📷 <b>Foto</b>",text)
        self.assertIn("La foto de perfil ha cambiado.",text)
        self.assertNotIn("Antes:",text)
        self.assertNotIn("Después:",text)

    def test_photo_visibility(self):
        text=change_text("pt","Test",123,[("photo","present","absent")],self.when)
        self.assertIn("deixou de estar visível para o bot",text)
        text=change_text("en","Test",123,[("photo","absent","updated")],self.when)
        self.assertIn("visible to the bot again",text)

    def test_mixed_changes(self):
        text=change_text("pt","Test",123,[("first_name","A","B"),("photo","present","updated")],self.when)
        self.assertIn("⬅️ <b>Antes:</b> A",text)
        self.assertIn("➡️ <b>Depois:</b> B",text)
        self.assertIn("A foto de perfil foi alterada.",text)
        self.assertEqual(text.count("Antes:"),1)

    def test_premium_siren(self):
        for lang in ("pt","en","es"):
            text=change_text(lang,"Test",123,[("first_name","A","B")],self.when)
            self.assertTrue(text.startswith('<tg-emoji emoji-id="5069257617801479497">🚨</tg-emoji>'))
            plain=change_text(lang,"Test",123,[("first_name","A","B")],self.when,premium=False)
            self.assertTrue(plain.startswith("🚨 "))
            self.assertNotIn("<tg-emoji",plain)

    def test_original_labels_in_each_language(self):
        from app.i18n import tr
        expected = {
            "pt": ("👤 <b>Usuário:</b>", "✏️ <b>O que mudou:</b>", "⬅️ <b>Antes:</b>", "➡️ <b>Depois:</b>", "➕ Adicionar bot ao grupo"),
            "en": ("👤 <b>User:</b>", "✏️ <b>What changed:</b>", "⬅️ <b>Before:</b>", "➡️ <b>After:</b>", "➕ Add bot to group"),
            "es": ("👤 <b>Usuario:</b>", "✏️ <b>Qué cambió:</b>", "⬅️ <b>Antes:</b>", "➡️ <b>Después:</b>", "➕ Añadir bot al grupo"),
        }
        for lang, labels in expected.items():
            text=change_text(lang,"Test",123,[("username","old","new")],self.when)
            for label in labels[:4]:
                self.assertIn(label,text)
            self.assertIn("🆔 <b>ID:</b>",text)
            self.assertIn("🖊 <b>Username</b>",text)
            self.assertEqual(tr(lang,"alert_add_group"),labels[4])
