"""Legacy-inspired group alert layout, with safe HTML and localized labels."""
from html import escape
from .i18n import tr, display_value
from .dates import format_date

def format_alert_date(when,lang):
    return format_date(when,lang)

SIREN_EMOJI_ID = '5069257617801479497'

def change_text(lang,first_name,user_id,changes,when,*,premium=True):
    date=format_alert_date(when,lang)
    siren=f'<tg-emoji emoji-id="{SIREN_EMOJI_ID}">🚨</tg-emoji>' if premium else "🚨"
    sections=[
        f"{siren} <b>{tr(lang,'change')}</b>",
        f"{tr(lang,'alert_user')} <b>{escape(first_name or '—')}</b>\n{tr(lang,'alert_id')} <code>{int(user_id)}</code>",
        tr(lang,'alert_changed'),
    ]
    for field,old,new in changes:
        if field=="photo":
            key="alert_photo_hidden" if new=="absent" else ("alert_photo_visible" if old=="absent" else "alert_photo_updated")
            sections.append(
                f"📷 <b>{escape(tr(lang,'alert_photo'))}</b>\n"
                f"🕒 {date}\n"
                f"{tr(lang,key)}"
            )
            continue
        # Older queued entries may have a redacted previous value. Do not invent it.
        before_line=(f"{tr(lang,'alert_before')} {escape(display_value(lang,field,old))}\n" if old is not None else "")
        after=display_value(lang,field,new)
        sections.append(
            f"🖊 <b>{escape(tr(lang,'alert_username' if field=='username' else field))}</b>\n"
            f"🕒 {date}\n"
            f"{before_line}"
            f"{tr(lang,'alert_after')} {escape(after)}"
        )
    return "\n\n".join(sections)
