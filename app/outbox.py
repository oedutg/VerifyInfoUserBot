"""Transactional alert delivery. At-least-once on ambiguous network failures."""
import asyncio
import json
import logging
import time
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from .i18n import tr
from .notifications import change_text

log=logging.getLogger(__name__)
FIELDS=("first_name","last_name","username","photo")

def selected(changes,group):
    return [change for change in changes if group["alerts"] and change[0] in group["alert_fields"]]

async def enqueue(c,chat_id,uid,first_name,changes,when):
    if changes:
        await c.execute("""INSERT INTO alert_outbox(chat_id,user_id,first_name,observed_at,payload)
            VALUES($1,$2,$3,$4,$5::jsonb)""",chat_id,uid,first_name,when,json.dumps(changes,ensure_ascii=False))

async def metric(c,name,amount=1):
    await c.execute("""INSERT INTO delivery_metrics(name,total) VALUES($1,$2)
        ON CONFLICT(name) DO UPDATE SET total=delivery_metrics.total+EXCLUDED.total""",name,amount)

async def send(bot,row,lang,changes):
    args=(lang,row["first_name"],row["user_id"],changes,row["observed_at"])
    username=(await bot.me()).username
    keys=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=tr(lang,"alert_add_group"),url=f"https://t.me/{username}?startgroup=true",style="success")]])
    try:
        await bot.send_message(row["chat_id"],change_text(*args),parse_mode="HTML",protect_content=True,reply_markup=keys)
    except TelegramBadRequest as exc:
        if not any(x in str(exc).lower() for x in ("custom emoji","custom_emoji","tg-emoji","can't parse entities","can't use emoji")):
            raise
        await bot.send_message(row["chat_id"],change_text(*args,premium=False),parse_mode="HTML",protect_content=True,reply_markup=keys)

async def deliver_one(pool,bot):
    async with pool.acquire() as c,c.transaction():
        candidate=await c.fetchrow("""SELECT id,chat_id,user_id FROM alert_outbox a
            WHERE due_at<=now() AND created_at>=now()-interval '1 day' AND NOT EXISTS (
                SELECT 1 FROM alert_outbox earlier WHERE earlier.chat_id=a.chat_id
                AND earlier.user_id=a.user_id AND earlier.id<a.id AND earlier.created_at>=now()-interval '1 day')
            ORDER BY due_at,id LIMIT 1""")
        if not candidate:
            return False
        # Same lock order as observe/delete; recheck after acquiring locks.
        await c.execute("SELECT pg_advisory_xact_lock($1)",candidate["user_id"])
        group=await c.fetchrow("SELECT enabled,notice_sent,alerts,alert_fields,lang FROM groups WHERE chat_id=$1 FOR SHARE",candidate["chat_id"])
        row=await c.fetchrow("SELECT * FROM alert_outbox WHERE id=$1 AND due_at<=now() FOR UPDATE",candidate["id"])
        if not row:
            return True
        uid=row["user_id"]
        excluded=await c.fetchval("SELECT EXISTS(SELECT 1 FROM monitoring_exclusions WHERE user_id=$1) OR EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",uid)
        active=await c.fetchval("SELECT active FROM profiles WHERE chat_id=$1 AND user_id=$2",row["chat_id"],uid)
        changes=selected(json.loads(row["payload"]),group) if group and group["enabled"] and group["notice_sent"] and active and not excluded else []
        if not changes:
            await c.execute("DELETE FROM alert_outbox WHERE id=$1",row["id"])
            await metric(c,"cancelled")
            return True
        started=time.monotonic()
        try:
            await asyncio.wait_for(send(bot,row,group["lang"],changes),timeout=10)
        except TelegramRetryAfter as exc:
            await c.execute("UPDATE alert_outbox SET due_at=now()+$2*interval '1 second' WHERE id=$1",row["id"],float(max(1,exc.retry_after)))
            await metric(c,"rate_limited")
        except (TelegramBadRequest,TelegramForbiddenError):
            await c.execute("DELETE FROM alert_outbox WHERE id=$1",row["id"])
            await metric(c,"failed")
        except Exception as exc:
            await metric(c,"retries")
            if row["attempts"]>=7:
                await c.execute("DELETE FROM alert_outbox WHERE id=$1",row["id"])
                await metric(c,"failed")
            else:
                await c.execute("UPDATE alert_outbox SET attempts=attempts+1,due_at=now()+$2*interval '1 second' WHERE id=$1",row["id"],float(min(300,2**(row["attempts"]+1))))
            log.warning("Alert delivery failed: %s",type(exc).__name__)
        else:
            await c.execute("DELETE FROM alert_outbox WHERE id=$1",row["id"])
            await metric(c,"sent")
            await metric(c,"sent_ms",round((time.monotonic()-started)*1000))
        return True

async def worker(pool,bot):
    while True:
        try:
            did_work=await deliver_one(pool,bot)
            await asyncio.sleep(0.15 if did_work else 0.5)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Outbox worker failed: %s",type(exc).__name__)
            await asyncio.sleep(3)
