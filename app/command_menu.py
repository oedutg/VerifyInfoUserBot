"""One localized command catalog for native Telegram menus and help."""
import asyncio
import logging
import os
from html import escape
from aiogram.types import (BotCommand, BotCommandScopeDefault, BotCommandScopeAllPrivateChats,
    BotCommandScopeAllGroupChats, BotCommandScopeAllChatAdministrators, BotCommandScopeChat,
    BotCommandScopeChatAdministrators)
from .config import is_bot_admin, parse_admin_ids
from .i18n import language,tr

log=logging.getLogger(__name__)
LANGS=("pt","en","es")
# Descriptions in pt, en, es. Command identifiers stay stable across languages.
CATALOG={
    "start":("Abrir menu inicial","Open main menu","Abrir menú principal"),
    "help":("Como usar e lista de comandos","How to use and command list","Cómo usar y lista de comandos"),
    "history":("Consultar meu histórico","View my history","Consultar mi historial"),
    "export":("Exportar meu histórico TXT","Export my history as TXT","Exportar mi historial TXT"),
    "lang":("Selecionar idioma","Select language","Seleccionar idioma"),
    "privacy":("Privacidade e dados pessoais","Privacy and personal data","Privacidad y datos personales"),
    "id":("Consultar identificadores","View identifiers","Consultar identificadores"),
    "myinfo":("Informações da minha conta","My account information","Información de mi cuenta"),
    "ping":("Verificar resposta do bot","Check bot response","Comprobar respuesta del bot"),
    "version":("Versão e novidades","Version and release notes","Versión y novedades"),
    "chatinfo":("Informações deste grupo","Group information","Información del grupo"),
    "status":("Situação do monitoramento","Monitoring status","Estado del monitoreo"),
    "admins":("Administradores do grupo","Group administrators","Administradores del grupo"),
    "checkadmin":("Verificar cargo respondendo à mensagem","Verify role by replying to a message","Verificar cargo respondiendo al mensaje"),
    "settings":("Configurar idioma e alertas do grupo","Configure group language and alerts","Configurar idioma y alertas del grupo"),
    "stats":("Estatísticas de alterações","Change statistics","Estadísticas de cambios"),
    "admin":("Painel administrativo privado","Private administration panel","Panel administrativo privado"),
    "backup":("Criar backup privado do banco","Create private database backup","Crear copia privada de la base"),
    "broadcast":("Preparar comunicado aos grupos inscritos","Draft announcement to opted-in groups","Preparar comunicado a grupos inscritos"),
}
PRIVATE=("start","help","history","export","lang","privacy","id","myinfo","ping","version")
GROUP=("start","help","chatinfo","status","admins","checkadmin","id","ping","version")
GROUP_ADMIN=GROUP+("settings","lang","stats")
OWNER=PRIVATE+("stats","admin","backup","broadcast")
HEADINGS={
    "pt":("📖 Como usar","Comandos disponíveis","Comandos administrativos","As mudanças são observadas quando uma mensagem comum chega após a alteração. O histórico pessoal fica no privado."),
    "en":("📖 How to use","Available commands","Administrative commands","Changes are observed when a regular message arrives after the change. Personal history is available in private."),
    "es":("📖 Cómo usar","Comandos disponibles","Comandos administrativos","Los cambios se observan al recibir un mensaje normal después del cambio. El historial personal está disponible en privado."),
}
def description(cmd,lang):
    return CATALOG[cmd][LANGS.index(language(lang))]

def commands(lang, names):
    return [BotCommand(command=cmd,description=description(cmd,lang)) for cmd in names]

def help_text(lang,group=False,admin=False):
    lang=language(lang)
    heading,common,restricted,note=HEADINGS[lang]
    base=GROUP if group else PRIVATE
    extra=(GROUP_ADMIN[len(GROUP):] if group else OWNER[len(PRIVATE):]) if admin else ()
    def section(label,names):
        return "<b>"+label+"</b>\n"+"\n".join(f"/{cmd} — {escape(description(cmd,lang))}" for cmd in names)
    text=tr(lang,"group_help" if group else "help")+"\n\n"+section(common,base)
    if extra: text+="\n\n"+section(restricted,extra)
    return text

# All explicit chat scopes use a language-neutral entry and override pt/en/es
# variants too, because Telegram prefers language-specific commands in a scope.
async def register(bot,scope,lang,names,*,fixed=False):
    variants=("",*LANGS) if fixed else ("",)
    for code in variants:
        await asyncio.wait_for(bot.set_my_commands(commands=commands(lang,names),scope=scope,language_code=code),timeout=8)

async def safe_register(bot,scope,lang,names,*,fixed=False):
    try:
        await register(bot,scope,lang,names,fixed=fixed)
        return True
    except Exception as exc:
        log.warning("Command menu sync failed: %s",type(exc).__name__)
        return False

async def sync_private(bot,uid,lang):
    return await safe_register(bot,BotCommandScopeChat(chat_id=uid),lang,OWNER if is_bot_admin(uid) else PRIVATE,fixed=True)

async def sync_group(bot,cid,lang):
    a=await safe_register(bot,BotCommandScopeChat(chat_id=cid),lang,GROUP,fixed=True)
    b=await safe_register(bot,BotCommandScopeChatAdministrators(chat_id=cid),lang,GROUP_ADMIN,fixed=True)
    return a and b

async def bootstrap(bot,pool):
    scopes=((BotCommandScopeDefault(),PRIVATE),(BotCommandScopeAllPrivateChats(),PRIVATE),
            (BotCommandScopeAllGroupChats(),GROUP),(BotCommandScopeAllChatAdministrators(),GROUP_ADMIN))
    for scope,names in scopes:
        for code in ("",*LANGS):
            try:
                await asyncio.wait_for(bot.set_my_commands(commands=commands(code or "en",names),scope=scope,language_code=code),timeout=8)
            except Exception as exc:
                log.warning("Default command menu sync failed: %s",type(exc).__name__)
    async with pool.acquire() as c:
        groups=await c.fetch("SELECT chat_id,lang FROM groups WHERE enabled AND notice_sent")
        users=await c.fetch("SELECT user_id,lang FROM user_settings")
    # Only restore explicitly saved menu preferences, not imported profile records.
    for r in groups:
        await sync_group(bot,r["chat_id"],r["lang"])
        await asyncio.sleep(0.1)
    known={r["user_id"]:r["lang"] for r in users}
    for uid in parse_admin_ids(os.getenv("ADMIN_IDS","")):
        known.setdefault(uid,"en")
    for uid,lang in known.items():
        await sync_private(bot,uid,lang)
        await asyncio.sleep(0.1)
