import time
import asyncio
import logging
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, InlineKeyboardButton as Button
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from .ui import kb, button, home, home_text, page, export_history, privacy_keys, back, add_group_keys, support_button
from .rich_ui import answer_menu, edit_menu, editable_menu
from .db import observe
from .i18n import language, tr
from .photo import check_photo
from .features import L as feature_labels
from .command_menu import sync_private, sync_group, help_text
from .config import is_bot_admin
from .subscription import subscription_state, settings as sub_settings

log=logging.getLogger(__name__)
router=Router()
group=F.chat.type.in_({"group","supergroup"})
private=F.chat.type=="private"

def usable(m):
    return m.from_user and not m.from_user.is_bot and not m.sender_chat

async def lang_for(pool,m):
    async with pool.acquire() as c:
        if m.chat.type=="private":
            return await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",m.from_user.id) or language(m.from_user.language_code)
        return await c.fetchval("SELECT lang FROM groups WHERE chat_id=$1",m.chat.id) or language(m.from_user.language_code)

def subscription_screen(lang,state):
    config=sub_settings()
    rows=[]
    if config:
        rows.append((Button(text=tr(lang,"sub_join"),url=config.url,style="primary"),))
    rows.append((button(lang,"sub_check","ui:subcheck"),))
    rows.append((button(lang,"privacy_button","ui:privacy"),button(lang,"language_button","ui:langs")))
    rows.append((support_button(lang),))
    return tr(lang,"sub_error" if state=="unavailable" else "sub_required"),kb(*rows)

async def group_admin(bot,cid,uid):
    try:
        return (await bot.get_chat_member(cid,uid)).status in {"creator","administrator"}
    except TelegramAPIError:
        return False

def languages(lang,group_mode=False):
    prefix="grp:lang:" if group_mode else "ui:lang:"
    rows=[(Button(text=("✓ " if lang==code else "")+name,callback_data=prefix+code,style="success" if lang==code else None),)
          for code,name in (("pt","🇧🇷 Português"),("en","🇬🇧 English"),("es","🇪🇸 Español"))]
    rows.append((button(lang,"home_button","grp:home" if group_mode else "ui:home"),))
    return kb(*rows)

# Serialize notice delivery across concurrent webhook updates in this process.
_NOTICE_LOCKS=tuple(asyncio.Lock() for _ in range(128))

async def group_notice(pool,bot,cid,lang):
    async with _NOTICE_LOCKS[cid % len(_NOTICE_LOCKS)]:
        await _send_group_notice(pool,bot,cid,lang)

async def _send_group_notice(pool,bot,cid,lang):
    # One worker claims a notice; failed sends are retried at most once a minute.
    async with pool.acquire() as c:
        row=await c.fetchrow("""UPDATE groups SET notice_attempt_at=$2
          WHERE chat_id=$1 AND enabled AND NOT notice_sent AND notice_attempt_at <= $2-60
          RETURNING lang,notice_generation,notice_attempt_at""",cid,int(time.time()))
    if not row: return
    try:
        username=(await bot.me()).username
        await bot.send_message(cid,tr(row["lang"],"added"),parse_mode="HTML",
          reply_markup=kb((Button(text=tr(row["lang"],"private_button"),url=f"https://t.me/{username}"),)))
    except TelegramAPIError as exc:
        log.warning("Monitoring notice failed: %s",type(exc).__name__)
        return
    async with pool.acquire() as c:
        await c.execute("""UPDATE groups SET notice_sent=true
          WHERE chat_id=$1 AND enabled AND notice_generation=$2 AND notice_attempt_at=$3""",
          cid,row["notice_generation"],row["notice_attempt_at"])

async def ensure_group(pool,bot,cid,lang):
    async with pool.acquire() as c:
        await c.execute("INSERT INTO groups(chat_id,lang,enabled) VALUES($1,$2,true) ON CONFLICT DO NOTHING",cid,lang)
        # Existing installations may contain old disabled rows from the manual-activation era.
        await c.execute("UPDATE groups SET enabled=true WHERE chat_id=$1 AND NOT enabled AND membership_update=0",cid)
    await group_notice(pool,bot,cid,lang)

async def group_activation(handler,event,data):
    # Group discovery is independent of profile tracking and command routing.
    if event.chat.type in {"group","supergroup"}:
        lang=language(getattr(event.from_user,"language_code",None))
        await ensure_group(data["pool"],data["bot"],event.chat.id,lang)
    return await handler(event,data)

async def render_group(pool,cid,lang):
    async with pool.acquire() as c:
        active=await c.fetchval("SELECT enabled AND notice_sent FROM groups WHERE chat_id=$1",cid)
    return tr(lang,"group_settings",status=tr(lang,"status_on" if active else "status_off")),kb((button(lang,"language_button","grp:langs"),),(Button(text=feature_labels[lang]["filters"],callback_data="prefs:home",style="primary"),))

@router.message(CommandStart())
async def start(m,pool,bot):
    if not usable(m): return
    lang=await lang_for(pool,m)
    if m.chat.type=="private":
        await sync_private(bot,m.from_user.id,lang)
        state=await subscription_state(bot,m.from_user.id)
        if state!="allowed":
            text,keys=subscription_screen(lang,state)
            return await answer_menu(m,text,keys)
        await answer_menu(m,home_text(lang),home(lang,(await bot.me()).username))
    elif m.chat.type in {"group","supergroup"}:
        await ensure_group(pool,bot,m.chat.id,lang)
        await sync_group(bot,m.chat.id,lang)
        await answer_menu(m,tr(lang,"group_help"),kb((Button(text=tr(lang,"private_button"),url=f"https://t.me/{(await bot.me()).username}",style="primary"),)),protect_content=False)

@router.message(Command("help","ajuda","ayuda"))
async def help_command(m,pool,bot):
    if not usable(m): return
    lang=await lang_for(pool,m)
    username=(await bot.me()).username
    if m.chat.type=="private":
        await sync_private(bot,m.from_user.id,lang)
        await answer_menu(m,help_text(lang,admin=is_bot_admin(m.from_user.id)),add_group_keys(lang,username))
    elif m.chat.type in {"group","supergroup"}:
        admin=await group_admin(bot,m.chat.id,m.from_user.id)
        await answer_menu(m,help_text(lang,group=True,admin=admin),
            kb((Button(text=tr(lang,"private_button"),url=f"https://t.me/{username}",style="primary"),)),protect_content=False)

@router.message(private,Command("privacy","privacidade"))
async def privacy(m,pool,config):
    if usable(m):
        lang=await lang_for(pool,m)
        await answer_menu(m,tr(lang,"privacy",days=config.retention_days),privacy_keys(lang))

@router.message(private,Command("lang","idioma"))
async def private_language(m,pool):
    if usable(m):
        lang=await lang_for(pool,m)
        await answer_menu(m,tr(lang,"language_screen"),languages(lang))

@router.message(group,Command("settings","config","configuracoes","lang","idioma"))
async def settings(m,bot,pool):
    if not usable(m): return
    lang=await lang_for(pool,m)
    if not await group_admin(bot,m.chat.id,m.from_user.id):
        return await m.answer(tr(lang,"admin"))
    await ensure_group(pool,bot,m.chat.id,lang)
    text,keys=await render_group(pool,m.chat.id,lang)
    await answer_menu(m,text,keys,protect_content=False)

@router.callback_query(F.data.startswith("grp:"))
async def group_menu(q,pool,bot):
    m=q.message
    if not isinstance(m,Message) or m.chat.type not in {"group","supergroup"}:
        return await q.answer()
    async with pool.acquire() as c:
        lang=await c.fetchval("SELECT lang FROM groups WHERE chat_id=$1",m.chat.id) or language(q.from_user.language_code)
    if not await group_admin(bot,m.chat.id,q.from_user.id):
        return await q.answer(tr(lang,"admin"),show_alert=True)
    action=q.data[4:]
    await q.answer()
    if action=="langs":
        text,keys=tr(lang,"language_screen"),languages(lang,True)
    elif action.startswith("lang:") and action[5:] in {"pt","en","es"}:
        lang=action[5:]
        async with pool.acquire() as c:
            await c.execute("UPDATE groups SET lang=$2 WHERE chat_id=$1",m.chat.id,lang)
        await sync_group(bot,m.chat.id,lang)
        text,keys=tr(lang,"lang_saved"),languages(lang,True)
    elif action=="home":
        text,keys=await render_group(pool,m.chat.id,lang)
    else: return
    await edit(m,text,keys)

@router.message(Command("history","historico","export","exportar"))
async def history(m,pool):
    if not usable(m): return
    lang=await lang_for(pool,m)
    if m.chat.type!="private":
        return await m.answer(tr(lang,"private"))
    if m.text.split()[0].split("@")[0] in {"/export","/exportar"}:
        document=await export_history(pool,m.from_user.id,lang)
        if document:
            await m.answer_document(document,caption=tr(lang,"export_done"),reply_markup=back(lang),protect_content=True)
        else:
            await m.answer(tr(lang,"empty"),reply_markup=back(lang),protect_content=True)
    else:
        text,keys=await page(pool,m.from_user.id,lang,0)
        await answer_menu(m,text,keys)

async def edit(m,text,keys):
    await edit_menu(m,text,keys)

@router.callback_query(F.data.startswith("ui:"))
async def menu(q,pool,config,bot):
    m=q.message
    if not isinstance(m,Message) or m.chat.type!="private" or m.chat.id!=q.from_user.id:
        return await q.answer()
    uid=q.from_user.id
    async with pool.acquire() as c:
        lang=await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",uid) or language(q.from_user.language_code)
    action=q.data[3:]
    await q.answer()
    username=(await bot.me()).username
    # Personal-data access, privacy and language remain available regardless of channel membership.
    if action in {"home","subcheck"} or action.startswith(("erase","request")):
        state=await subscription_state(bot,uid)
        if state!="allowed":
            text,keys=subscription_screen(lang,state)
            if not editable_menu(m):
                await answer_menu(m,text,keys)
            else:
                await edit(m,text,keys)
            return
        if action=="subcheck": action="home"
    if action.startswith("h:") and action[2:].isascii() and action[2:].isdigit():
        text,keys=await page(pool,uid,lang,int(action[2:]))
    elif action=="export":
        document=await export_history(pool,uid,lang)
        if document:
            await m.answer_document(document,caption=tr(lang,"export_done"),protect_content=True)
            text=tr(lang,"export_screen")
        else: text=tr(lang,"empty")
        keys=kb((button(lang,"history_button","ui:h:0"),),(button(lang,"home_button","ui:home"),))
    elif action=="langs":
        text,keys=tr(lang,"language_screen"),languages(lang)
    elif action.startswith("lang:") and action[5:] in {"pt","en","es"}:
        lang=action[5:]
        async with pool.acquire() as c:
            await c.execute("INSERT INTO user_settings(user_id,lang) VALUES($1,$2) ON CONFLICT(user_id) DO UPDATE SET lang=EXCLUDED.lang",uid,lang)
        await sync_private(bot,uid,lang)
        text,keys=tr(lang,"lang_saved"),languages(lang)
    elif action=="privacy":
        text,keys=tr(lang,"privacy",days=config.retention_days),privacy_keys(lang)
    elif action=="help":
        text,keys=help_text(lang,admin=is_bot_admin(uid)),add_group_keys(lang,username)
    elif action=="home" or action.startswith(("erase","request")):
        text,keys=home_text(lang),home(lang,username)
    else: return
    # Document messages cannot be edited as text.
    if not editable_menu(m):
        await answer_menu(m,text,keys)
    else:
        await edit(m,text,keys)

@router.my_chat_member()
async def membership(event,pool,event_update,bot):
    if event.chat.type not in {"group","supergroup"}: return
    status=event.new_chat_member.status
    present=status in {"member","administrator","creator"} or (status=="restricted" and event.new_chat_member.is_member)
    lang=language(event.from_user.language_code)
    async with pool.acquire() as c:
        await c.execute("""INSERT INTO groups(chat_id,lang,enabled,membership_update)
          VALUES($1,$2,$3,$4) ON CONFLICT(chat_id) DO UPDATE SET
          enabled=EXCLUDED.enabled,membership_update=EXCLUDED.membership_update,
          notice_sent=CASE WHEN groups.enabled=EXCLUDED.enabled THEN groups.notice_sent ELSE false END,
          notice_generation=groups.notice_generation+CASE WHEN groups.enabled<>EXCLUDED.enabled THEN 1 ELSE 0 END,
          notice_attempt_at=CASE WHEN groups.enabled=EXCLUDED.enabled THEN groups.notice_attempt_at ELSE 0 END
          WHERE groups.membership_update < EXCLUDED.membership_update""",event.chat.id,lang,present,event_update.update_id)
    if present:
        await group_notice(pool,bot,event.chat.id,lang)
        await sync_group(bot,event.chat.id,lang)

@router.message(group)
async def tracker(m,pool,event_update,bot):
    if not usable(m): return
    if m.text and m.text.startswith("/"): return
    # The dispatcher activation middleware runs before this handler.
    await observe(pool,m.chat.id,m.from_user,event_update.update_id,int(m.date.timestamp()))
    await check_photo(pool,bot,m.chat.id,m.from_user.id)
