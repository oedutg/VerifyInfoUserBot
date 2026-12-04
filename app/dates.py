"""Display timestamps in regional defaults without modifying stored UTC epochs."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from .i18n import language

ZONES = {
    "pt": "America/Sao_Paulo",
    "en": "America/New_York",
    "es": "Europe/Madrid",
}

def format_date(when, lang):
    lang = language(lang)
    if isinstance(when, (int, float)):
        when = datetime.fromtimestamp(when, timezone.utc)
    elif when.tzinfo is None or when.utcoffset() is None:
        when = when.replace(tzinfo=timezone.utc)
    local = when.astimezone(ZoneInfo(ZONES[lang]))
    pattern = "%m/%d/%Y %H:%M:%S" if lang == "en" else "%d/%m/%Y %H:%M:%S"
    offset = local.strftime("%z")
    return f"{local.strftime(pattern)} (UTC{offset[:3]}:{offset[3:]})"
