import hashlib
import time
from .outbox import enqueue
from aiogram.exceptions import TelegramAPIError

async def set_photo(pool,chat_id,uid,enabled):
    async with pool.acquire() as c,c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
        row=await c.fetchrow("""UPDATE profiles SET photo_enabled=$3,
          photo_fingerprint=NULL,last_photo_check=0,photo_epoch=photo_epoch+1
          WHERE chat_id=$1 AND user_id=$2 AND active RETURNING user_id""",chat_id,uid,enabled)
        return bool(row)

async def check_photo(pool,bot,chat_id,uid):
    now=int(time.time())
    async with pool.acquire() as c:
        row=await c.fetchrow("""UPDATE profiles SET last_photo_check=$3
            WHERE chat_id=$1 AND user_id=$2 AND active AND photo_enabled
            AND EXISTS (SELECT 1 FROM groups WHERE groups.chat_id=profiles.chat_id AND enabled AND notice_sent)
            AND NOT EXISTS (SELECT 1 FROM monitoring_exclusions WHERE monitoring_exclusions.user_id=$2)
            AND NOT EXISTS (SELECT 1 FROM removal_requests WHERE removal_requests.user_id=$2)
            AND last_photo_check <= $3-600 RETURNING photo_epoch""",chat_id,uid,now)
    if not row:
        return
    epoch=row["photo_epoch"]
    try:
        photos=await bot.get_user_profile_photos(user_id=uid,limit=1)
    except TelegramAPIError:
        return
    if photos.photos and photos.photos[0]:
        fingerprint=hashlib.sha256(photos.photos[0][-1].file_unique_id.encode()).hexdigest()
    else:
        fingerprint=""
    async with pool.acquire() as c,c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
        group=await c.fetchrow("SELECT enabled,alerts,lang,notice_sent,alert_fields FROM groups WHERE chat_id=$1 FOR SHARE",chat_id)
        if not group or not group["enabled"] or not group["notice_sent"]: return
        if await c.fetchval("SELECT EXISTS(SELECT 1 FROM monitoring_exclusions WHERE user_id=$1) OR EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",uid): return
        profile=await c.fetchrow("SELECT first_name,active,photo_enabled,photo_epoch,photo_fingerprint,last_alert,last_photo_check FROM profiles WHERE chat_id=$1 AND user_id=$2 FOR UPDATE",chat_id,uid)
        if not profile or not profile["active"] or not profile["photo_enabled"] or profile["photo_epoch"]!=epoch or profile["last_photo_check"]!=now:
            return
        old=profile["photo_fingerprint"]
        await c.execute("UPDATE profiles SET photo_fingerprint=$3 WHERE chat_id=$1 AND user_id=$2",chat_id,uid,fingerprint)
        if old is None or old==fingerprint: return
        # Only availability/change markers are stored in history, never image data or file IDs.
        before="present" if old else "absent"
        after="updated" if fingerprint else "absent"
        await c.execute("INSERT INTO changes(chat_id,user_id,field,before_value,after_value,observed_at) VALUES($1,$2,'photo',$3,$4,$5)",chat_id,uid,before,after,now)
        if group["alerts"] and "photo" in group["alert_fields"]:
            await c.execute("UPDATE profiles SET last_alert=$3 WHERE chat_id=$1 AND user_id=$2",chat_id,uid,now)
            await enqueue(c,chat_id,uid,profile["first_name"],[("photo",before,after)],now)
            return group["lang"],before,after
