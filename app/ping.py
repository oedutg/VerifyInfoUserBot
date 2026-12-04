"""On-demand health checks, with aggregate diagnostics restricted to private admin chats."""
import asyncio
import time
from aiogram import Router
from aiogram.filters import Command
from .config import is_bot_admin
from .i18n import language
from .rich_ui import answer_menu

router = Router()
STARTED = time.monotonic()
TIMEOUT = 5

LABELS = {
    "pt": ("Diagnóstico do bot", "Bot API", "PostgreSQL", "Webhook", "Updates pendentes",
           "Conexões webhook", "Tempo de atividade", "Grupos ativos / cadastrados",
           "Usuários observados (novo)", "Alterações novas", "Perfis legados",
           "Alterações legadas", "Online", "Falha", "Indisponível", "Resposta do comando",
           "Com atraso na fila", "Última observação", "Sem observações"),
    "en": ("Bot diagnostics", "Bot API", "PostgreSQL", "Webhook", "Pending updates",
           "Webhook connections", "Uptime", "Active / registered groups",
           "Observed users (new)", "New changes", "Legacy profiles",
           "Legacy changes", "Online", "Failed", "Unavailable", "Command response",
           "Pending queue", "Last observation", "No observations"),
    "es": ("Diagnóstico del bot", "Bot API", "PostgreSQL", "Webhook", "Actualizaciones pendientes",
           "Conexiones webhook", "Tiempo de actividad", "Grupos activos / registrados",
           "Usuarios observados (nuevo)", "Cambios nuevos", "Perfiles legados",
           "Cambios legados", "En línea", "Fallo", "No disponible", "Respuesta del comando",
           "Cola pendiente", "Última observación", "Sin observaciones"),
}

async def probe(call):
    start = time.monotonic()
    try:
        result = await asyncio.wait_for(call(), timeout=TIMEOUT)
        return True, round((time.monotonic()-start)*1000), result
    except Exception:
        # Never expose credentials, URLs or exception bodies.
        return False, round((time.monotonic()-start)*1000), None

async def database(pool, uid):
    async with pool.acquire() as c:
        row = await c.fetchrow("""SELECT
            (SELECT lang FROM user_settings WHERE user_id=$1) AS lang,
            (SELECT count(*) FROM groups) AS groups,
            (SELECT count(*) FROM groups WHERE enabled AND notice_sent) AS active_groups,
            (SELECT count(DISTINCT user_id) FROM profiles WHERE active) AS users,
            (SELECT count(*) FROM changes) AS changes,
            (SELECT count(*) FROM legacy_profiles) AS legacy_profiles,
            (SELECT count(*) FROM legacy_changes) AS legacy_changes,
            (SELECT max(seen_at) FROM profiles) AS last_seen,
            (SELECT count(*) FROM alert_outbox) AS alert_queue,
            (SELECT total FROM delivery_metrics WHERE name='sent') AS sent,
            (SELECT total FROM delivery_metrics WHERE name='failed') AS failed,
            (SELECT total FROM delivery_metrics WHERE name='retries') AS retries,
            (SELECT total FROM delivery_metrics WHERE name='sent_ms') AS sent_ms
        """, uid)
        return dict(row)

def duration(seconds):
    days, rem = divmod(max(0,int(seconds)),86400)
    hours, rem = divmod(rem,3600)
    minutes, seconds = divmod(rem,60)
    return f"{days}d {hours:02}h {minutes:02}m {seconds:02}s"

def render(lang, api, db, webhook, expected_url, elapsed, uptime):
    labels=LABELS[language(lang)]
    (title,api_label,db_label,wh_label,pending,connections,up,groups,users,changes,
     old_profiles,old_changes,ok,failed,unknown,response,queued,last_seen,no_seen)=labels
    def status(probe_result):
        return f"{'🟢 '+ok if probe_result[0] else '🔴 '+failed} ({probe_result[1]} ms)"
    lines=[f"🏓 <b>{title}</b>",f"🤖 <b>{api_label}:</b> {status(api)}",
           f"🗄 <b>{db_label}:</b> {status(db)}"]
    if webhook[0]:
        info=webhook[2]
        valid=info.url==expected_url and "message" in (info.allowed_updates or [])
        wh_status=("🟢 "+ok if valid else "🔴 "+failed)
        if valid and info.pending_update_count:
            wh_status="🟡 "+queued
        lines.extend([f"🔗 <b>{wh_label}:</b> {wh_status}",
                      f"📥 <b>{pending}:</b> {info.pending_update_count}",
                      f"🔌 <b>{connections}:</b> {info.max_connections if info.max_connections is not None else '—'}"])
    else:
        lines.append(f"🔗 <b>{wh_label}:</b> 🔴 {unknown}")
    lines.extend([f"⏱ <b>{response}:</b> {elapsed} ms",f"🕒 <b>{up}:</b> {duration(uptime)}"])
    if db[0]:
        r=db[2]
        seen=duration(time.time()-r["last_seen"]) if r["last_seen"] is not None else no_seen
        lines.extend(["",f"💬 <b>{groups}:</b> {r['active_groups']}/{r['groups']}",
                      f"👥 <b>{users}:</b> {r['users']}",
                      f"📜 <b>{changes}:</b> {r['changes']}",
                      f"📦 <b>{old_profiles}:</b> {r['legacy_profiles']}",
                      f"🗃 <b>{old_changes}:</b> {r['legacy_changes']}",
                      f"📡 <b>{last_seen}:</b> {seen}"])
        queue_labels={"pt":("Fila de alertas","Entregues","Falhas","Retentativas","Tempo médio de envio"),"en":("Alert queue","Delivered","Failures","Retries","Mean send time"),"es":("Cola de alertas","Entregadas","Fallos","Reintentos","Tiempo medio de envío")}[language(lang)]
        for label,key in zip(queue_labels,("alert_queue","sent","failed","retries")):
            lines.append(f"▫️ <b>{label}:</b> {r.get(key) or 0}")
        if r.get("sent"):
            lines.append(f"▫️ <b>{queue_labels[4]}:</b> {round((r.get('sent_ms') or 0)/r['sent'])} ms")
    return "\n".join(lines)

@router.message(Command("ping"))
async def ping(m, bot, pool, config):
    if not m.from_user or m.from_user.is_bot or m.sender_chat:
        return
    started=time.monotonic()
    if not (m.chat.type=="private" and m.chat.id==m.from_user.id and is_bot_admin(m.from_user.id)):
        # Public liveness only; do not expose internal metrics or query profile tables.
        await m.answer(f"🏓 Pong! {round((time.monotonic()-started)*1000)} ms")
        return
    api,db,webhook=await asyncio.gather(
        probe(bot.get_me),
        probe(lambda: database(pool,m.from_user.id)),
        probe(bot.get_webhook_info),
    )
    lang=(db[2].get("lang") if db[0] else None) or language(m.from_user.language_code)
    text=render(lang,api,db,webhook,f"http://127.0.0.1:{config.port}/webhook",
                round((time.monotonic()-started)*1000),time.monotonic()-STARTED)
    await answer_menu(m,text)
