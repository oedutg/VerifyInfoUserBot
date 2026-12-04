"""Group-local information and private administrative tools."""
import asyncio
import time
import secrets
from html import escape
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardButton
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from .config import is_bot_admin
from .i18n import language,tr
from .ui import kb
from .rich_ui import answer_menu,edit_menu
from .backup import create_backup
from .outbox import FIELDS

router=Router()
VERSION="0.7.0"
BROADCASTS={}
broadcast_lock=asyncio.Lock()
L={
 "pt": dict(id="Identificadores",my="Minha conta",chat="Informações do grupo",status="Monitoramento",admins="Administradores",stats="Estatísticas",version="Versão",name="Nome",members="Membros",user="Usuário",group="Grupo",message="Mensagem",on="Ativo",off="Inativo",days="Últimas 24h / 7 dias / 30 dias",changes="Alterações",new="Usuários observados",legacy="Perfis legados",pending="Fila de alertas",sent="Enviados",failed="Falhas",retry="Retentativas",private="Use este comando no privado.",admin="Apenas administradores autorizados.",group_only="Use em um grupo.",error="Consulta indisponível.",backup="Backup",backup_ok="Backup local validado",broadcast="Comunicado",confirm="Confirmar envio",cancel="Cancelar",opt="Comunicados do bot",filters="Tipos de alertas",check="Verificação de administrador",not_admin="Não possui cargo de administrador neste grupo.",is_admin="É administrador neste grupo.",reply="Responda à mensagem da conta a verificar.",usage="Use /broadcast seguido do texto do comunicado.",expired="Confirmação expirada.",done="Enviados / falhas",busy="Já existe um envio em andamento.",release="Comandos informativos, filtros por grupo, fila persistente e backups."),
 "en": dict(id="Identifiers",my="My account",chat="Group information",status="Monitoring",admins="Administrators",stats="Statistics",version="Version",name="Name",members="Members",user="User",group="Group",message="Message",on="Active",off="Inactive",days="Last 24h / 7 days / 30 days",changes="Changes",new="Observed users",legacy="Legacy profiles",pending="Alert queue",sent="Sent",failed="Failures",retry="Retries",private="Use this command in private.",admin="Authorized administrators only.",group_only="Use in a group.",error="Query unavailable.",backup="Backup",backup_ok="Local backup validated",broadcast="Announcement",confirm="Confirm send",cancel="Cancel",opt="Bot announcements",filters="Alert types",check="Administrator verification",not_admin="Not an administrator in this group.",is_admin="An administrator in this group.",reply="Reply to the account's message.",usage="Use /broadcast followed by the announcement text.",expired="Confirmation expired.",done="Sent / failed",busy="A broadcast is already running.",release="Information commands, group filters, persistent queue and backups."),
 "es": dict(id="Identificadores",my="Mi cuenta",chat="Información del grupo",status="Monitoreo",admins="Administradores",stats="Estadísticas",version="Versión",name="Nombre",members="Miembros",user="Usuario",group="Grupo",message="Mensaje",on="Activo",off="Inactivo",days="Últimas 24h / 7 días / 30 días",changes="Cambios",new="Usuarios observados",legacy="Perfiles legados",pending="Cola de alertas",sent="Enviados",failed="Fallos",retry="Reintentos",private="Usa este comando en privado.",admin="Solo administradores autorizados.",group_only="Usa en un grupo.",error="Consulta no disponible.",backup="Copia de seguridad",backup_ok="Copia local validada",broadcast="Comunicado",confirm="Confirmar envío",cancel="Cancelar",opt="Comunicados del bot",filters="Tipos de alertas",check="Verificación de administrador",not_admin="No es administrador de este grupo.",is_admin="Es administrador de este grupo.",reply="Responde al mensaje de la cuenta.",usage="Usa /broadcast seguido del texto del comunicado.",expired="Confirmación caducada.",done="Enviados / fallos",busy="Ya hay un envío en curso.",release="Comandos informativos, filtros por grupo, cola persistente y copias de seguridad.")
}

def usable(m):
    return m.from_user and not m.from_user.is_bot and not m.sender_chat

def owner(m):
    return usable(m) and m.chat.type=="private" and m.chat.id==m.from_user.id and is_bot_admin(m.from_user.id)

async def locale(pool,m):
    async with pool.acquire() as c:
        if m.chat.type=="private":
            code=await c.fetchval("SELECT lang FROM user_settings WHERE user_id=$1",m.from_user.id)
        else:
            code=await c.fetchval("SELECT lang FROM groups WHERE chat_id=$1",m.chat.id)
    return language(code or m.from_user.language_code)

async def group_admin(bot,cid,uid):
    try:
        return (await bot.get_chat_member(cid,uid)).status in {"creator","administrator"}
    except TelegramAPIError:
        return False

def title(s):
    return f"<b>{s}</b>"

def field(label,value):
    return f"<b>{label}:</b> {escape(str(value))}"

def group_controls(lang,row):
    l=L[lang]
    rows=[]
    for key in FIELDS:
        enabled=key in row["alert_fields"]
        rows.append((InlineKeyboardButton(text=("✓ " if enabled else "○ ")+tr(lang,key),callback_data="prefs:"+key,style="success" if enabled else None),))
    enabled=row["broadcast_opt_in"]
    rows.append((InlineKeyboardButton(text=("✓ " if enabled else "○ ")+l["opt"],callback_data="prefs:broadcast",style="success" if enabled else None),))
    rows.append((InlineKeyboardButton(text=tr(lang,"home_button"),callback_data="grp:home"),))
    return title(l["filters"]),kb(*rows)

async def preferences(pool,cid,lang):
    async with pool.acquire() as c:
        row=await c.fetchrow("SELECT alert_fields,broadcast_opt_in FROM groups WHERE chat_id=$1",cid)
    return group_controls(lang,row) if row else (L[lang]["error"],None)

@router.callback_query(F.data.startswith("prefs:"))
async def prefs(q,pool,bot):
    m=q.message
    if not isinstance(m,Message) or m.chat.type not in {"group","supergroup"}:
        return await q.answer()
    if not await group_admin(bot,m.chat.id,q.from_user.id):
        return await q.answer("Admin only",show_alert=True)
    key=q.data.split(":",1)[1]
    if key not in (*FIELDS,"broadcast","home"):
        return await q.answer()
    async with pool.acquire() as c:
        if key=="broadcast":
            await c.execute("UPDATE groups SET broadcast_opt_in=NOT broadcast_opt_in WHERE chat_id=$1",m.chat.id)
        elif key in FIELDS:
            await c.execute("""UPDATE groups SET alert_fields=CASE WHEN $2=ANY(alert_fields)
                THEN array_remove(alert_fields,$2) ELSE array_append(alert_fields,$2) END WHERE chat_id=$1""",m.chat.id,key)
        lang=await c.fetchval("SELECT lang FROM groups WHERE chat_id=$1",m.chat.id) or "en"
    await q.answer()
    text,keys=await preferences(pool,m.chat.id,lang)
    await edit_menu(m,text,keys)

@router.message(Command("id","myinfo","chatinfo","status","admins","stats","version","checkadmin"))
async def info(m,pool,bot,command):
    if not usable(m): return
    lang=await locale(pool,m)
    l=L[lang]
    cmd=command.command.lower()
    group=m.chat.type in {"group","supergroup"}
    if cmd=="version":
        return await answer_menu(m,title(l["version"])+f"\nVerifyInfoUserBot {VERSION}\n\n"+l["release"])
    if cmd=="id":
        lines=[title(l["id"]),field(l["user"],m.from_user.id),field(l["group"],m.chat.id),field(l["message"],m.message_id)]
        if group and m.reply_to_message:
            lines.append(field(l["message"]+" ↩",m.reply_to_message.message_id))
            if await group_admin(bot,m.chat.id,m.from_user.id) and m.reply_to_message.from_user and not m.reply_to_message.sender_chat:
                lines.append(field(l["user"]+" ↩",m.reply_to_message.from_user.id))
        return await answer_menu(m,"\n".join(lines))
    if cmd=="myinfo":
        if group: return await m.answer(l["private"])
        u=m.from_user
        return await answer_menu(m,"\n".join([title(l["my"]),field("ID",u.id),field(l["name"],u.full_name),field("Username","@"+u.username if u.username else "—")]))
    if cmd=="stats":
        if not owner(m) and not (group and await group_admin(bot,m.chat.id,m.from_user.id)):
            return await m.answer(l["admin"])
        async with pool.acquire() as c:
            scope=None if owner(m) else m.chat.id
            row=await c.fetchrow("""SELECT count(*) AS total,
                count(*) FILTER (WHERE observed_at >= $2-86400) AS day,
                count(*) FILTER (WHERE observed_at >= $2-604800) AS week,
                count(*) FILTER (WHERE observed_at >= $2-2592000) AS month
                FROM changes WHERE ($1::bigint IS NULL OR chat_id=$1)""",scope,int(time.time()))
            lines=[title(l["stats"]),field(l["changes"],row["total"]),field(l["days"],f"{row['day']} / {row['week']} / {row['month']}")]
            if owner(m):
                for label,sql in [(l["new"],"SELECT count(DISTINCT user_id) FROM profiles WHERE active"),(l["legacy"],"SELECT count(*) FROM legacy_profiles"),(l["pending"],"SELECT count(*) FROM alert_outbox")]:
                    lines.append(field(label,await c.fetchval(sql)))
                metrics=dict((r["name"],r["total"]) for r in await c.fetch("SELECT name,total FROM delivery_metrics"))
                for label,k in [(l["sent"],"sent"),(l["failed"],"failed"),(l["retry"],"retries")]:
                    lines.append(field(label,metrics.get(k,0)))
        return await answer_menu(m,"\n".join(lines))
    if not group: return await m.answer(l["group_only"])
    if cmd in {"chatinfo","status"}:
        async with pool.acquire() as c:
            row=await c.fetchrow("SELECT enabled,notice_sent,alerts,alert_fields FROM groups WHERE chat_id=$1",m.chat.id)
        active=bool(row and row["enabled"] and row["notice_sent"])
        lines=[title(l["chat"] if cmd=="chatinfo" else l["status"]),field(l["name"],m.chat.title or "—"),field("ID",m.chat.id),field(l["status"],l["on"] if active else l["off"])]
        if cmd=="chatinfo":
            try: lines.append(field(l["members"],await bot.get_chat_member_count(m.chat.id)))
            except TelegramAPIError: pass
        if row:
            lines.append(field(l["filters"],", ".join(tr(lang,k) for k in row["alert_fields"]) if row["alerts"] else "—"))
        return await answer_menu(m,"\n".join(lines))
    if cmd=="admins":
        try:
            admins=await bot.get_chat_administrators(m.chat.id)
        except TelegramAPIError: return await m.answer(l["error"])
        lines=[title(l["admins"])]
        for a in [a for a in admins if not a.is_anonymous][:20]:
            if not a.is_anonymous:
                lines.append("• "+escape(a.user.full_name)+(" (@"+escape(a.user.username)+")" if a.user.username else ""))
        return await answer_menu(m,"\n".join(lines))
    if cmd=="checkadmin":
        target=m.reply_to_message
        if not target or target.sender_chat or not target.from_user: return await m.answer(l["reply"])
        try:
            status=await bot.get_chat_member(m.chat.id,target.from_user.id)
        except TelegramAPIError: return await m.answer(l["error"])
        return await answer_menu(m,title(l["check"])+"\n"+(l["is_admin"] if status.status in {"creator","administrator"} else l["not_admin"]))

@router.message(Command("backup"))
async def backup(m,pool,config):
    if not owner(m): return
    lang=await locale(pool,m)
    l=L[lang]
    try:
        path=await create_backup(config)
    except Exception:
        return await m.answer(l["error"])
    await answer_menu(m,title(l["backup"])+"\n"+l["backup_ok"]+"\n"+escape(path.name))

@router.message(Command("broadcast"))
async def broadcast(m,pool,command):
    if not owner(m): return
    lang=await locale(pool,m)
    l=L[lang]
    text=(command.args or "").strip()
    if not text or len(text)>2000: return await m.answer(l["usage"])
    now=time.monotonic()
    for k,v in list(BROADCASTS.items()):
        if v[2]<now: BROADCASTS.pop(k,None)
    # One pending draft per owner, short expiration, no stored recipient details.
    for k,v in list(BROADCASTS.items()):
        if v[0]==m.from_user.id: BROADCASTS.pop(k,None)
    nonce=secrets.token_urlsafe(12)
    BROADCASTS[nonce]=(m.from_user.id,text,now+300)
    async with pool.acquire() as c:
        count=await c.fetchval("SELECT count(*) FROM groups WHERE enabled AND notice_sent AND broadcast_opt_in")
    keys=kb((InlineKeyboardButton(text=l["confirm"],callback_data="bc:send:"+nonce,style="success"),InlineKeyboardButton(text=l["cancel"],callback_data="bc:cancel:"+nonce,style="danger")))
    await answer_menu(m,title(l["broadcast"])+f" ({count})\n\n"+escape(text),keys)

@router.callback_query(F.data.startswith("bc:"))
async def broadcast_confirm(q,pool,bot):
    m=q.message
    if not isinstance(m,Message) or m.chat.type!="private" or m.chat.id!=q.from_user.id or not is_bot_admin(q.from_user.id):
        return await q.answer()
    parts=q.data.split(":",2)
    if len(parts)!=3: return await q.answer()
    _,action,nonce=parts
    draft=BROADCASTS.get(nonce)
    lang=language(q.from_user.language_code)
    l=L[lang]
    if not draft or draft[0]!=q.from_user.id or draft[2]<time.monotonic():
        return await q.answer(l["expired"],show_alert=True)
    if action=="cancel":
        BROADCASTS.pop(nonce,None)
        await q.answer()
        return await edit_menu(m,l["cancel"],None)
    if action!="send": return await q.answer()
    if broadcast_lock.locked(): return await q.answer(l["busy"],show_alert=True)
    BROADCASTS.pop(nonce,None)
    await q.answer()
    async with broadcast_lock:
        async with pool.acquire() as c:
            recipients=await c.fetch("SELECT chat_id FROM groups WHERE enabled AND notice_sent AND broadcast_opt_in ORDER BY chat_id")
        sent=failed=0
        for r in recipients:
            async with pool.acquire() as c,c.transaction():
                allowed=await c.fetchval("SELECT enabled AND notice_sent AND broadcast_opt_in FROM groups WHERE chat_id=$1 FOR SHARE",r["chat_id"])
                if not allowed: continue
                try:
                    await asyncio.wait_for(bot.send_message(r["chat_id"],draft[1],parse_mode=None),timeout=10)
                    sent+=1
                except TelegramRetryAfter as exc:
                    failed+=1
                    # Stop rather than flood or keep a webhook open for a long retry.
                    break
                except (TelegramAPIError,TimeoutError):
                    failed+=1
            await asyncio.sleep(0.1)
        await edit_menu(m,title(l["broadcast"])+"\n"+field(l["done"],f"{sent} / {failed}")+f" ({len(recipients)})",None)
