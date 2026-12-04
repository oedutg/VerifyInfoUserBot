import os
import re
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Config:
    database_url: str
    token: str
    secret: str
    api_base: str
    port: int
    webhook_connections: int
    http_connections: int
    concurrency: int
    retention_days: int

    @classmethod
    def load(cls, require_bot=True):
        c = cls(
            os.environ["DATABASE_URL"], os.getenv("BOT_TOKEN", ""),
            os.getenv("WEBHOOK_SECRET", ""),
            os.getenv("API_BASE", "http://127.0.0.1:8081"),
            int(os.getenv("PORT", "8080")),
            int(os.getenv("WEBHOOK_CONNECTIONS", "200")),
            int(os.getenv("HTTP_CONNECTIONS", "200")),
            int(os.getenv("HANDLER_CONCURRENCY", "20")),
            int(os.getenv("RETENTION_DAYS", "180")),
        )
        if require_bot and (not c.token or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", c.secret)):
            raise ValueError("Configure BOT_TOKEN and a valid WEBHOOK_SECRET")
        if not (1 <= c.port <= 65535 and 1 <= c.webhook_connections <= 100000
                and 1 <= c.http_connections <= 1000 and 1 <= c.concurrency <= 200
                and 1 <= c.retention_days <= 3650):
            raise ValueError("Invalid configuration limits")
        from .subscription import settings
        settings()
        return c

def parse_admin_ids(raw):
    if not raw.strip():
        return frozenset()
    parts = [item.strip() for item in raw.split(",")]
    if any(not re.fullmatch(r"[0-9]{1,19}", item) or not 0 < int(item) < 2**63 for item in parts):
        raise ValueError("ADMIN_IDS must contain comma-separated positive Telegram user IDs")
    return frozenset(map(int, parts))

def is_bot_admin(user_id):
    return user_id in parse_admin_ids(os.getenv("ADMIN_IDS", ""))
