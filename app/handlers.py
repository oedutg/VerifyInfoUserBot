from html import escape
from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import BufferedInputFile, Message, InlineKeyboardButton as Button
from .ui import kb, button, home, page, export_history
from aiogram.exceptions import TelegramAPIError
from .db import observe, values
from .i18n import language, tr, display_value
from .photo import set_photo, check_photo
from .admin import request_removal

router = Router()
group = F.chat.type.in_({"group", "supergroup"})

def usable(message):
    return message.from_user and not message.from_user.is_bot and not message.sender_chat

async def lang_for(pool, m):
    if m.chat.type == "private":
        async with pool.acquire() as c:
            return await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",m.from_user.id) or language(m.from_user.language_code)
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
        lang=await lang_for(pool,m)
        if m.chat.type=="private":
            await m.answer(tr(lang,"home")+"\n\n"+tr(lang,"help"),parse_mode="HTML",reply_markup=home(lang))
        else:
            await m.answer(tr(lang,"group_help"),parse_mode="HTML")

@router.message(Command("privacy", "privacidade"))
async def privacy(m, pool, config):
    if usable(m):
        await m.answer(tr(await lang_for(pool,m), "privacy", days=config.retention_days),parse_mode="HTML")

@router.message(F.chat.type=="private", Command("lang","idioma"))
async def private_language(m,pool):
    if not usable(m): return
    await m.answer(tr(await lang_for(pool,m),"language_button"),reply_markup=languages())

def languages():
    return kb((Button(text="🇧🇷 Português",callback_data="ui:lang:pt"),),
              (Button(text="🇬🇧 English",callback_data="ui:lang:en"),),
              (Button(text="🇪🇸 Español",callback_data="ui:lang:es"),))

@router.message(group, Command("settings","config","configuracoes","alerts","alertas"))
async def settings(m,bot,pool):
    if not usable(m): return
    lang=await lang_for(pool,m)
    if not await admin(m,bot): return await m.answer(tr(lang,"admin"))
    parts=m.text.split(maxsplit=1)
    if parts[0].split("@")[0] in {"/alerts","/alertas"} and len(parts)==2 and parts[1].lower() in {"on","off"}:
        async with pool.acquire() as c:
            await c.execute("INSERT INTO groups(chat_id,lang,alerts) VALUES($1,$2,$3) ON CONFLICT(chat_id) DO UPDATE SET alerts=EXCLUDED.alerts",m.chat.id,lang,parts[1].lower()=="on")
    async with pool.acquire() as c:
        row=await c.fetchrow("SELECT enabled,alerts FROM groups WHERE chat_id=$1",m.chat.id)
    await m.answer("\n".join([tr(lang,"settings"),tr(lang,"status_on" if row and row["enabled"] else "status_off"),tr(lang,"alerts_off" if row and not row["alerts"] else "alerts_on"),"/monitor on | off","/alerts on | off","/lang pt | en | es"]))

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
        await m.answer(tr(lang,"enabled" if arg=="on" else "disabled"),parse_mode="HTML")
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
            elif await c.fetchval("SELECT EXISTS(SELECT 1 FROM removal_requests WHERE user_id=$1)",uid):
                result="request_pending"
            else:
                await c.execute("INSERT INTO profiles(chat_id,user_id,first_name,last_name,username,seen_at,last_update) VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT(chat_id,user_id) DO UPDATE SET active=true,first_name=EXCLUDED.first_name,last_name=EXCLUDED.last_name,username=EXCLUDED.username,seen_at=EXCLUDED.seen_at,last_update=EXCLUDED.last_update,photo_enabled=false,photo_fingerprint=NULL,photo_epoch=profiles.photo_epoch+1 WHERE NOT profiles.active",cid,uid,*values(m.from_user),int(m.date.timestamp()),event_update.update_id)
                result="joined"
        else:
            await c.execute("UPDATE profiles SET active=false,photo_enabled=false,photo_fingerprint=NULL,photo_epoch=photo_epoch+1 WHERE chat_id=$1 AND user_id=$2",cid,uid)
            result="left"
    await m.answer(tr(lang,result))

@router.message(Command("forget","esquecer","removal","remocao"))
async def forget(m,pool):
    if not usable(m): return
    lang=await lang_for(pool,m)
    if m.chat.type!="private":
        return await m.answer(tr(lang,"private"))
    await m.answer(tr(lang,"request_confirm"),reply_markup=kb((button(lang,"request_send","ui:request:yes"),button(lang,"cancel","ui:home"))))

@router.message(Command("history","historico","export","exportar"))
async def history(m,pool):
    if not usable(m):
        return
    lang=await lang_for(pool,m)
    if m.chat.type!="private":
        return await m.answer(tr(lang,"private"))
    if m.text.split()[0].split("@")[0] in {"/export","/exportar"}:
        document=await export_history(pool,m.from_user.id,lang)
        if document: await m.answer_document(document,protect_content=True)
        else: await m.answer(tr(lang,"empty"))
    else:
        text,keys=await page(pool,m.from_user.id,lang,0)
        await m.answer(text,parse_mode="HTML",reply_markup=keys,protect_content=True)

@router.callback_query(F.data.startswith("ui:"))
async def menu(q,pool,config):
    m=q.message
    if not isinstance(m,Message) or m.chat.type!="private" or m.chat.id!=q.from_user.id:
        return await q.answer()
    uid=q.from_user.id
    async with pool.acquire() as c:
        lang=await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",uid) or language(q.from_user.language_code)
    action=q.data[3:]
    await q.answer()
    if action.startswith("h:") and action[2:].isdigit():
        text,keys=await page(pool,uid,lang,int(action[2:]))
    elif action=="export":
        document=await export_history(pool,uid,lang)
        if document: await m.answer_document(document,protect_content=True)
        else: await m.answer(tr(lang,"empty"))
        return
    elif action=="langs":
        text,keys=tr(lang,"language_button"),languages()
    elif action.startswith("lang:") and action[5:] in {"pt","en","es"}:
        lang=action[5:]
        async with pool.acquire() as c:
            await c.execute("INSERT INTO user_settings(user_id,lang) VALUES($1,$2) ON CONFLICT(user_id) DO UPDATE SET lang=EXCLUDED.lang",uid,lang)
        text,keys=tr(lang,"home"),home(lang)
    elif action=="privacy":
        text,keys=tr(lang,"privacy",days=config.retention_days),kb((button(lang,"home_button","ui:home"),))
    elif action in {"request","erase","erase:yes"}:
        text,keys=tr(lang,"request_confirm"),kb((button(lang,"request_send","ui:request:yes"),button(lang,"cancel","ui:home")))
    elif action=="request:yes":
        await request_removal(pool,uid)
        text,keys=tr(lang,"request_received"),home(lang)
    elif action=="home":
        text,keys=tr(lang,"home"),home(lang)
    else: return
    from aiogram.exceptions import TelegramBadRequest
    try:
        await m.edit_text(text,parse_mode="HTML" if action.startswith("h:") or action in {"home","privacy"} or action.startswith("lang:") else None,reply_markup=keys)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e).lower(): raise

@router.my_chat_member()
async def membership(event,pool):
    if event.chat.type in {"group","supergroup"} and event.new_chat_member.status in {"left","kicked"}:
        async with pool.acquire() as c:
            await c.execute("UPDATE groups SET enabled=false WHERE chat_id=$1",event.chat.id)
    elif event.chat.type in {"group","supergroup"} and event.old_chat_member.status in {"left","kicked"}:
        await event.bot.send_message(event.chat.id,tr(language(event.from_user.language_code),"added"))

@router.message(group, Command("photo","foto"))
async def photo_command(m,pool):
    if not usable(m): return
    lang=await lang_for(pool,m)
    args=m.text.split(maxsplit=1)
    if len(args)!=2 or args[1].lower() not in {"on","off"}:
        return await m.answer(tr(lang,"photo_usage"))
    enabled=args[1].lower()=="on"
    ok=await set_photo(pool,m.chat.id,m.from_user.id,enabled)
    await m.answer(tr(lang,("photo_on" if enabled else "photo_off") if ok else "photo_usage"))

@router.message(group)
async def tracker(m,pool,event_update,bot):
    if not usable(m):
        return
    result=await observe(pool,m.chat.id,m.from_user,event_update.update_id,int(m.date.timestamp()))
    if result:
        lang,changes=result
        lines=[f"🔔 <b>{tr(lang,'change')}</b>",f"👤 {escape(m.from_user.first_name)}",""]
        for field,old,new in changes:
            lines.extend([f"<b>{tr(lang,field)}</b>",f"↳ {tr(lang,'before')}: {escape(old or '—')}",f"↳ {tr(lang,'after')}: {escape(new or '—')}",""])
        await m.answer("\n".join(lines),parse_mode="HTML",protect_content=True)
    photo=await check_photo(pool,bot,m.chat.id,m.from_user.id)
    if photo:
        lang,old,new=photo
        await m.answer(f"🔔 <b>{tr(lang,'change')}</b>\n👤 {escape(m.from_user.first_name)}\n\n<b>{tr(lang,'photo')}</b>\n↳ {tr(lang,'before')}: {escape(display_value(lang,'photo',old))}\n↳ {tr(lang,'after')}: {escape(display_value(lang,'photo',new))}",parse_mode="HTML",protect_content=True)
