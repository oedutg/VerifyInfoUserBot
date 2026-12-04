import time
from pathlib import Path
import asyncpg
from .outbox import enqueue, selected

async def connect(config):
    pool = await asyncpg.create_pool(config.database_url, min_size=1, max_size=10)
    try:
        async with pool.acquire() as conn:
            await conn.execute(Path(__file__).with_name("schema.sql").read_text())
    except BaseException:
        await pool.close()
        raise
    return pool

def values(user):
    return (user.first_name or "", user.last_name or "", user.username or "")

async def observe(pool, chat_id, user, update_id, observed_at):
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock($1)", user.id)
        group = await conn.fetchrow("SELECT enabled,lang,alerts,notice_sent,alert_fields FROM groups WHERE chat_id=$1 FOR SHARE", chat_id)
        if not group or not group["enabled"] or not group["notice_sent"]:
            return None
        if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM monitoring_exclusions WHERE user_id=$1) OR EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",user.id):
            return None
        row = await conn.fetchrow("SELECT * FROM profiles WHERE chat_id=$1 AND user_id=$2 FOR UPDATE", chat_id, user.id)
        if not row:
            await conn.execute("""INSERT INTO profiles(chat_id,user_id,first_name,last_name,username,seen_at,last_update)
                VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING""",chat_id,user.id,*values(user),observed_at,update_id)
            return None
        if not row["active"] or observed_at < row["seen_at"] or (observed_at == row["seen_at"] and update_id <= row["last_update"]):
            return None
        fields = ("first_name", "last_name", "username")
        current = values(user)
        changes = [(field, row[field], val) for field, val in zip(fields, current) if row[field] != val]
        now = int(time.time())
        alerts = selected(changes,group)
        alert = bool(alerts)
        await conn.execute(
            """UPDATE profiles SET first_name=$3,last_name=$4,username=$5,
            seen_at=$6,last_update=$7,last_alert=CASE WHEN $8 THEN $9 ELSE last_alert END
            WHERE chat_id=$1 AND user_id=$2""",
            chat_id, user.id, *current, observed_at, update_id, alert, now
        )
        if changes:
            await conn.executemany(
                "INSERT INTO changes(chat_id,user_id,field,before_value,after_value,observed_at) VALUES($1,$2,$3,$4,$5,$6)",
                [(chat_id, user.id, *change, observed_at) for change in changes]
            )
        await enqueue(conn,chat_id,user.id,current[0],alerts,observed_at)
        return (group["lang"], alerts) if alert else None
