from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import BufferedInputFile
from aiogram.exceptions import TelegramAPIError
from .db import observe, values
from .i18n import language, tr

router = Router()
group = F.chat.type.in_({"group", "supergroup"})

def usable(message):
    return message.from_user and not message.from_user.is_bot and not message.sender_chat

async def lang_for(pool, m):
    if m.chat.type == "private":
        return language(m.from_user.language_code)
    async with pool.acquire() as c:
        return await c.fetchval("SELECT lang FROM groups WHERE chat_id=$1", m.chat.id) or language(m.from_user.language_code)

async def admin(m, bot):
    try:
        return (await bot.get_chat_member(m.chat.id, m.from_user.id)).status in {"creator", "administrator"}
    except TelegramAPIError:
        return False

@router.message(CommandStart())
async def start(m, pool):
    if usable(m):
        await m.answer(tr(await lang_for(pool,m), "help"))

@router.message(Command("privacy", "privacidade"))
async def privacy(m, pool, config):
    if usable(m):
        await m.answer(tr(await lang_for(pool,m), "privacy", days=config.retention_days))

@router.message(group, Command("monitor", "lang", "idioma"))
async def configure(m, bot, pool):
    if not usable(m):
        return
    lang = await lang_for(pool,m)
    if not await admin(m,bot):
        return await m.answer(tr(lang,"admin"))
    parts = m.text.split(maxsplit=1)
    command = parts[0].split("@")[0]
    arg = parts[1].strip().lower() if len(parts)>1 else ""
    cid = m.chat.id
    if command == "/monitor" and arg in {"on","off"}:
        async with pool.acquire() as c, c.transaction():
            await c.execute("INSERT INTO groups(chat_id,lang,enabled) VALUES($1,$2,$3) ON CONFLICT(chat_id) DO UPDATE SET enabled=EXCLUDED.enabled",cid,lang,arg=="on")
            if arg=="off":
                await c.execute("DELETE FROM profiles WHERE chat_id=$1",cid)
        await m.answer(tr(lang,"enabled" if arg=="on" else "disabled"))
    elif command != "/monitor" and arg in {"pt","en","es"}:
        async with pool.acquire() as c:
            await c.execute("INSERT INTO groups(chat_id,lang) VALUES($1,$2) ON CONFLICT(chat_id) DO UPDATE SET lang=EXCLUDED.lang",cid,arg)
        await m.answer(tr(arg,"lang"))
    else:
        await m.answer(tr(lang,"usage" if command=="/monitor" else "lang_usage"))

@router.message(group, Command("optin","participar","optout","sair"))
async def consent(m, pool, event_update):
    if not usable(m):
        return
    lang=await lang_for(pool,m)
    cid, uid=m.chat.id,m.from_user.id
    joining=m.text.split()[0].split("@")[0] in {"/optin","/participar"}
    async with pool.acquire() as c, c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
        if joining:
            enabled=await c.fetchval("SELECT enabled FROM groups WHERE chat_id=$1 FOR SHARE",cid)
            if not enabled:
                result="inactive"
            else:
                await c.execute("INSERT INTO profiles(chat_id,user_id,first_name,last_name,username,seen_at,last_update) VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING",cid,uid,*values(m.from_user),int(m.date.timestamp()),event_update.update_id)
                result="joined"
        else:
            await c.execute("DELETE FROM profiles WHERE chat_id=$1 AND user_id=$2",cid,uid)
            result="left"
    await m.answer(tr(lang,result))

@router.message(Command("forget","esquecer"))
async def forget(m,pool):
    if not usable(m):
        return
    lang=await lang_for(pool,m)
    if m.chat.type!="private":
        return await m.answer(tr(lang,"private"))
    async with pool.acquire() as c,c.transaction():
        await c.execute("SELECT pg_advisory_xact_lock($1)",m.from_user.id)
        await c.execute("DELETE FROM profiles WHERE user_id=$1",m.from_user.id)
    await m.answer(tr(lang,"forgotten"))

@router.message(Command("history","historico","export","exportar"))
async def history(m,pool):
    if not usable(m):
        return
    lang=await lang_for(pool,m)
    if m.chat.type!="private":
        return await m.answer(tr(lang,"private"))
    export=m.text.split()[0].split("@")[0] in {"/export","/exportar"}
    async with pool.acquire() as c:
        rows=await c.fetch("SELECT field,before_value,after_value,observed_at FROM changes WHERE user_id=$1 ORDER BY observed_at DESC,id DESC LIMIT $2",m.from_user.id,5000 if export else 20)
    if not rows:
        return await m.answer(tr(lang,"empty"))
    blocks=[f"{tr(lang,r['field'])} · {datetime.fromtimestamp(r['observed_at'],timezone.utc):%Y-%m-%d %H:%M UTC}\n{r['before_value'] or '—'} → {r['after_value'] or '—'}" for r in rows]
    if export:
        return await m.answer_document(BufferedInputFile("\n\n".join(blocks).encode(),filename="history.txt"),protect_content=True)
    for block in blocks:
        await m.answer(block,protect_content=True)

@router.my_chat_member()
async def membership(event,pool):
    if event.chat.type in {"group","supergroup"} and event.new_chat_member.status in {"left","kicked"}:
        async with pool.acquire() as c:
            await c.execute("DELETE FROM groups WHERE chat_id=$1",event.chat.id)

@router.message(group)
async def tracker(m,pool,event_update):
    if not usable(m):
        return
    result=await observe(pool,m.chat.id,m.from_user,event_update.update_id,int(m.date.timestamp()))
    if result:
        lang,changes=result
        lines=[f"🔔 {tr(lang,'change')} — {m.from_user.first_name}"]
        lines.extend(f"{tr(lang,field)}: {old or '—'} → {new or '—'}" for field,old,new in changes)
        await m.answer("\n".join(lines),protect_content=True)
