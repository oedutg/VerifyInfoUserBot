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

FIELDS=("first_name","last_name","username")

def differences(baseline,current):
    if baseline is None:
        return []
    return [(field,baseline[field],val) for field,val in zip(FIELDS,current) if baseline[field]!=val]

def public_changes(changes,local):
    # A prior value observed solely elsewhere must not be published here.
    return [(field,old if local and local[field]==old else None,new) for field,old,new in changes]

async def observe(pool, chat_id, user, update_id, observed_at):
    async with pool.acquire() as conn, conn.transaction():
        # Serialize observations across groups, including concurrent first messages.
        await conn.execute("SELECT pg_advisory_xact_lock($1)", user.id)
        group=await conn.fetchrow("SELECT enabled,lang,alerts,notice_sent,alert_fields FROM groups WHERE chat_id=$1 FOR SHARE",chat_id)
        if not group or not group["enabled"] or not group["notice_sent"]:
            return None
        if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM monitoring_exclusions WHERE user_id=$1) OR EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",user.id):
            return None
        local=await conn.fetchrow("SELECT * FROM profiles WHERE chat_id=$1 AND user_id=$2 FOR UPDATE",chat_id,user.id)
        if local and not local["active"]:
            return None
        # Only live observations; the imported global archive is never consulted.
        baseline=await conn.fetchrow("""SELECT first_name,last_name,username,seen_at,last_update
            FROM profiles WHERE user_id=$1 AND active
            ORDER BY seen_at DESC,last_update DESC,chat_id DESC LIMIT 1""",user.id)
        if baseline and (observed_at,update_id)<=(baseline["seen_at"],baseline["last_update"]):
            return None
        current=values(user)
        changes=differences(baseline,current)
        alerts=selected(public_changes(changes,local),group)
        now=int(time.time())
        await conn.execute("""INSERT INTO profiles(chat_id,user_id,first_name,last_name,username,seen_at,last_update,last_alert)
            VALUES($1,$2,$3,$4,$5,$6,$7,CASE WHEN $8 THEN $9 ELSE 0 END)
            ON CONFLICT(chat_id,user_id) DO UPDATE SET first_name=EXCLUDED.first_name,
            last_name=EXCLUDED.last_name,username=EXCLUDED.username,seen_at=EXCLUDED.seen_at,
            last_update=EXCLUDED.last_update,
            last_alert=CASE WHEN $8 THEN $9 ELSE profiles.last_alert END""",
            chat_id,user.id,*current,observed_at,update_id,bool(alerts),now)
        if changes:
            await conn.executemany(
                "INSERT INTO changes(chat_id,user_id,field,before_value,after_value,observed_at) VALUES($1,$2,$3,$4,$5,$6)",
                [(chat_id,user.id,*change,observed_at) for change in changes])
        await enqueue(conn,chat_id,user.id,current[0],alerts,observed_at)
        return (group["lang"],alerts) if alerts else None
