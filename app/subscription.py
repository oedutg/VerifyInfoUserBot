"""Channel membership gate. No membership database or persistent tracking."""
import asyncio
import logging
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from aiogram.exceptions import TelegramAPIError
from .config import is_bot_admin

log=logging.getLogger(__name__)

@dataclass(frozen=True)
class Subscription:
    channel: int | str
    url: str

def parse_subscription(channel, url=""):
    channel=channel.strip()
    url=url.strip()
    if not channel:
        if url: raise ValueError("Configure FORCE_SUB_CHANNEL with FORCE_SUB_URL")
        return None
    if re.fullmatch(r"@[A-Za-z0-9_]{5,32}",channel):
        target=channel
        url=url or "https://t.me/"+channel[1:]
    elif re.fullmatch(r"-100[0-9]{5,16}",channel):
        target=int(channel)
        if not url: raise ValueError("FORCE_SUB_URL is required for numeric channel ID")
    else:
        raise ValueError("FORCE_SUB_CHANNEL must be @username or -100 channel ID")
    parsed=urlsplit(url)
    if parsed.scheme!="https" or parsed.netloc!="t.me" or not parsed.path.strip("/") or parsed.query or parsed.fragment:
        raise ValueError("FORCE_SUB_URL must be a Telegram HTTPS invite link")
    return Subscription(target,url)

def settings():
    return parse_subscription(os.getenv("FORCE_SUB_CHANNEL",""),os.getenv("FORCE_SUB_URL",""))

def is_member(member):
    return member.status in {"creator","administrator","member"} or (
        member.status=="restricted" and getattr(member,"is_member",False))

async def subscription_state(bot,uid):
    config=settings()
    if config is None or is_bot_admin(uid):
        return "allowed"
    try:
        member=await asyncio.wait_for(bot.get_chat_member(config.channel,uid),timeout=8)
    except (TelegramAPIError,TimeoutError):
        log.warning("Channel membership verification unavailable")
        return "unavailable"
    return "allowed" if is_member(member) else "required"
