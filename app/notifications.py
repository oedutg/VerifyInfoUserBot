"""Legacy-inspired group alert layout, with safe HTML and localized labels."""
from datetime import timezone
from html import escape
from .i18n import language, tr, display_value

def format_alert_date(when,lang):
    date=when.astimezone(timezone.utc)
    return date.strftime("%m/%d/%Y %H:%M:%S UTC" if language(lang)=="en" else "%d/%m/%Y %H:%M:%S UTC")

SIREN_EMOJI_ID = '5069257617801479497'

def change_text(lang,first_name,user_id,changes,when,*,premium=True):
    date=format_alert_date(when,lang)
    siren=f'<tg-emoji emoji-id="{SIREN_EMOJI_ID}">🚨</tg-emoji>' if premium else "🚨"
    sections=[
        f"{siren} <b>{tr(lang,'change')}</b>",
        f"{tr(lang,'alert_user')} <b>{escape(first_name or '—')}</b>\n{tr(lang,'alert_id')} <code>{int(user_id)}</code>",
        f"<b>{tr(lang,'alert_changed')}</b>",
    ]
    for field,old,new in changes:
        if field=="photo":
            key="alert_photo_hidden" if new=="absent" else ("alert_photo_visible" if old=="absent" else "alert_photo_updated")
            sections.append(
                f"📷 <b>{escape(tr(lang,field))}</b>\n"
                f"🕒 {date}\n"
                f"{tr(lang,key)}"
            )
            continue
        before=display_value(lang,field,old)
        after=display_value(lang,field,new)
        sections.append(
            f"🖊 <b>{escape(tr(lang,field))}</b>\n"
            f"🕒 {date}\n"
            f"{tr(lang,'alert_before')} {escape(before)}\n"
            f"{tr(lang,'alert_after')} {escape(after)}"
        )
    return "\n\n".join(sections)
