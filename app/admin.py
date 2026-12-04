"""Private owner-only administration. No group admin inherits these privileges."""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest
from .config import is_bot_admin
from .i18n import language, tr

router=Router()

def keys(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[list(row) for row in rows])

def b(lang,key,data):
    return InlineKeyboardButton(text=tr(lang,key),callback_data=data)

async def request_removal(pool,uid):
    async with pool.acquire() as c,c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
        await c.execute("UPDATE profiles SET active=false,photo_enabled=false,photo_fingerprint=NULL,photo_epoch=photo_epoch+1 WHERE user_id=$1",uid)
        await c.execute("INSERT INTO removal_requests(user_id) VALUES($1) ON CONFLICT DO NOTHING",uid)

async def admin_lang(pool,uid,default):
    async with pool.acquire() as c:
        return await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",uid) or language(default)

async def panel(pool,lang):
    async with pool.acquire() as c:
        row=await c.fetchrow("""SELECT
          (SELECT count(*) FROM groups) AS groups,
          (SELECT count(*) FROM groups WHERE enabled) AS enabled,
          (SELECT count(DISTINCT user_id) FROM profiles) AS users,
          (SELECT count(*) FROM profiles WHERE active) AS active,
          (SELECT count(*) FROM changes) AS changes,
          (SELECT count(*) FROM removal_requests) AS requests""")
    return tr(lang,"admin_panel",**dict(row)),keys((b(lang,"admin_requests","adm:requests"),),(b(lang,"admin_refresh","adm:home"),))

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
async def admin_command(m,pool):
    if not m.from_user or m.chat.type!="private" or m.chat.id!=m.from_user.id or not is_bot_admin(m.from_user.id):
        return
    lang=await admin_lang(pool,m.from_user.id,m.from_user.language_code)
    text,markup=await panel(pool,lang)
    await m.answer(text,parse_mode="HTML",reply_markup=markup,protect_content=True)

@router.callback_query(F.data.startswith("adm:"))
async def admin_callback(q,pool):
    m=q.message
    if not isinstance(m,Message) or m.chat.type!="private" or m.chat.id!=q.from_user.id or not is_bot_admin(q.from_user.id):
        return await q.answer()
    lang=await admin_lang(pool,q.from_user.id,q.from_user.language_code)
    action=q.data[4:]
    await q.answer()
    if action=="home":
        text,markup=await panel(pool,lang)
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
            await c.execute("DELETE FROM profiles WHERE user_id=$1",uid)
            await c.execute("DELETE FROM user_settings WHERE user_id=$1",uid)
            await c.execute("DELETE FROM removal_requests WHERE user_id=$1",uid)
        text=tr(lang,"admin_deleted")
        markup=keys((b(lang,"admin_requests","adm:requests"),),(b(lang,"admin_home","adm:home"),))
        # Best-effort confirmation; the user may have blocked the bot.
        try:
            await q.bot.send_message(uid,tr(language(None),"request_done"))
        except Exception:
            pass
    else:
        return
    try:
        await m.edit_text(text,parse_mode="HTML",reply_markup=markup)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e).lower(): raise
