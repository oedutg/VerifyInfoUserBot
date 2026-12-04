"""Private owner-only administration. No group admin inherits these privileges."""
import secrets
import time
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest
from .config import is_bot_admin
from .rich_ui import answer_menu, edit_menu
from .i18n import language, tr

router=Router()

def keys(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[list(row) for row in rows])

def b(lang,key,data):
    return InlineKeyboardButton(text=tr(lang,key),callback_data=data,style={"admin_delete":"danger","admin_records":"primary","admin_refresh":"success"}.get(key))

async def admin_lang(pool,uid,default):
    async with pool.acquire() as c:
        return await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",uid) or language(default)

async def panel(pool,lang,days):
    async with pool.acquire() as c:
        row=await c.fetchrow("""SELECT
          (SELECT count(*) FROM groups) AS groups,
          (SELECT count(*) FROM groups WHERE enabled) AS enabled,
          (SELECT count(*) FROM (SELECT user_id FROM profiles UNION SELECT user_id FROM legacy_profiles) AS all_users) AS users,
          (SELECT count(*) FROM profiles WHERE active) AS active,
          (SELECT count(*) FROM own_history_records) AS changes,
          (SELECT count(*) FROM removal_requests) AS requests,
          (SELECT count(*) FROM own_history_records WHERE observed_at < $1) AS expired""",int(time.time())-days*86400)
    return tr(lang,"admin_panel",**dict(row)),keys((b(lang,"admin_records","adm:records"),),(b(lang,"admin_refresh","adm:home"),))

async def pending(pool,lang,offset=0):
    offset=max(0,min(offset,100000))
    async with pool.acquire() as c:
        rows=await c.fetch("SELECT user_id FROM removal_requests ORDER BY requested_at,user_id LIMIT 11 OFFSET $1",offset)
    buttons=[(InlineKeyboardButton(text=str(r["user_id"]),callback_data=f"adm:review:{r['user_id']}"),) for r in rows[:10]]
    nav=[]
    if offset: nav.append(b(lang,"prev",f"adm:list:{max(0,offset-10)}"))
    if len(rows)>10: nav.append(b(lang,"next",f"adm:list:{offset+10}"))
    if nav: buttons.append(tuple(nav))
    buttons.append((b(lang,"admin_home","adm:home"),))
    return tr(lang,"admin_queue" if rows else "admin_empty"),keys(*buttons)

@router.message(Command("admin"))
async def admin_command(m,pool,config):
    if not m.from_user or m.chat.type!="private" or m.chat.id!=m.from_user.id or not is_bot_admin(m.from_user.id):
        return
    lang=await admin_lang(pool,m.from_user.id,m.from_user.language_code)
    parts=m.text.split()
    if len(parts)>1:
        if len(parts)!=3 or parts[1].lower() not in {"delete","apagar","borrar"} or not parts[2].isdigit() or not 0<int(parts[2])<2**63:
            return await m.answer(tr(lang,"admin_usage"))
        uid=int(parts[2])
        nonce=secrets.token_urlsafe(16)
        async with pool.acquire() as c:
            await c.execute("INSERT INTO admin_actions(token,admin_id,target_id,kind,expires_at) VALUES($1,$2,$3,'delete',now()+interval '5 minutes')",nonce,m.from_user.id,uid)
        text=tr(lang,"admin_manual_confirm",uid=uid)
        markup=keys((b(lang,"admin_delete",f"adm:execute:{nonce}"),),(b(lang,"cancel","adm:home"),))
    else:
        text,markup=await panel(pool,lang,config.retention_days)
    await answer_menu(m,text,markup)

@router.callback_query(F.data.startswith("adm:"))
async def admin_callback(q,pool,config):
    m=q.message
    if not isinstance(m,Message) or m.chat.type!="private" or m.chat.id!=q.from_user.id or not is_bot_admin(q.from_user.id):
        return await q.answer()
    lang=await admin_lang(pool,q.from_user.id,q.from_user.language_code)
    action=q.data[4:]
    await q.answer()
    if action=="home":
        text,markup=await panel(pool,lang,config.retention_days)
    elif action=="records":
        async with pool.acquire() as c:
            pending_count=await c.fetchval("SELECT count(*) FROM removal_requests")
        rows=[(b(lang,"admin_expiry","adm:expiry"),)]
        if pending_count: rows.append((b(lang,"admin_requests","adm:requests"),))
        rows.append((b(lang,"admin_home","adm:home"),))
        text,markup=tr(lang,"admin_records_screen"),keys(*rows)
    elif action=="expiry":
        nonce=secrets.token_urlsafe(16)
        async with pool.acquire() as c:
            await c.execute("INSERT INTO admin_actions(token,admin_id,kind,expires_at) VALUES($1,$2,'expiry',now()+interval '5 minutes')",nonce,q.from_user.id)
        text=tr(lang,"admin_expiry_confirm",days=config.retention_days)
        markup=keys((b(lang,"admin_delete",f"adm:execute:{nonce}"),),(b(lang,"cancel","adm:home"),))
    elif action.startswith("execute:"):
        token=action[8:]
        async with pool.acquire() as c,c.transaction():
            action_row=await c.fetchrow("DELETE FROM admin_actions WHERE token=$1 AND admin_id=$2 AND expires_at>now() RETURNING kind,target_id",token,q.from_user.id)
            if not action_row:
                text=tr(lang,"admin_expired_action")
            elif action_row["kind"]=="expiry":
                cutoff=int(time.time())-config.retention_days*86400
                await c.execute("DELETE FROM alert_outbox WHERE observed_at < $1",cutoff)
                await c.execute("DELETE FROM changes WHERE observed_at < $1",cutoff)
                await c.execute("DELETE FROM legacy_changes WHERE observed_at < $1",cutoff)
                await c.execute("DELETE FROM legacy_profiles WHERE seen_at < $1 AND NOT EXISTS (SELECT 1 FROM legacy_changes WHERE legacy_changes.user_id=legacy_profiles.user_id)",cutoff)
                await c.execute("DELETE FROM profiles WHERE active AND seen_at < $1 AND NOT EXISTS (SELECT 1 FROM changes WHERE changes.chat_id=profiles.chat_id AND changes.user_id=profiles.user_id)",cutoff)
                text=tr(lang,"admin_expiry_done")
            else:
                uid=action_row["target_id"]
                await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
                await c.execute("INSERT INTO monitoring_exclusions(user_id) VALUES($1) ON CONFLICT DO NOTHING",uid)
                await c.execute("DELETE FROM legacy_changes WHERE user_id=$1",uid)
                await c.execute("DELETE FROM legacy_profiles WHERE user_id=$1",uid)
                await c.execute("DELETE FROM profiles WHERE user_id=$1",uid)
                await c.execute("DELETE FROM user_settings WHERE user_id=$1",uid)
                await c.execute("DELETE FROM removal_requests WHERE user_id=$1",uid)
                text=tr(lang,"admin_deleted")
        markup=keys((b(lang,"admin_home","adm:home"),))
    elif action=="requests":
        text,markup=await pending(pool,lang)
    elif action.startswith("list:") and action[5:].isdigit():
        text,markup=await pending(pool,lang,int(action[5:]))
    elif action.startswith("review:") and action[7:].isdigit() and 0<int(action[7:])<2**63:
        uid=int(action[7:])
        async with pool.acquire() as c:
            exists=await c.fetchval("SELECT EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",uid)
        if not exists:
            text,markup=await pending(pool,lang)
        else:
            text=tr(lang,"admin_confirm",uid=uid)
            markup=keys((b(lang,"admin_delete",f"adm:delete:{uid}"),),(b(lang,"cancel","adm:requests"),))
    elif action.startswith("delete:") and action[7:].isdigit() and 0<int(action[7:])<2**63:
        uid=int(action[7:])
        async with pool.acquire() as c,c.transaction():
            await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
            if not await c.fetchval("SELECT EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",uid):
                return
            recipient_lang=await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",uid)
            await c.execute("INSERT INTO monitoring_exclusions(user_id) VALUES($1) ON CONFLICT DO NOTHING",uid)
            await c.execute("DELETE FROM legacy_changes WHERE user_id=$1",uid)
            await c.execute("DELETE FROM legacy_profiles WHERE user_id=$1",uid)
            await c.execute("DELETE FROM profiles WHERE user_id=$1",uid)
            await c.execute("DELETE FROM user_settings WHERE user_id=$1",uid)
            await c.execute("DELETE FROM removal_requests WHERE user_id=$1",uid)
        text=tr(lang,"admin_deleted")
        markup=keys((b(lang,"admin_requests","adm:requests"),),(b(lang,"admin_home","adm:home"),))
        # Best-effort confirmation; the user may have blocked the bot.
        try:
            await q.bot.send_message(uid,tr(language(recipient_lang),"request_done"))
        except Exception:
            pass
    else:
        return
    await edit_menu(m,text,markup)
