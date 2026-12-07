import argparse
import asyncio
import hmac
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.types import Update
from .config import Config
from .db import connect
from .handlers import router, group_activation
from .admin import router as admin_router
from .ping import router as ping_router
from .outbox import worker as delivery_worker
from .features import router as features_router
from .backup import automatic as automatic_backup
from .command_menu import bootstrap as sync_commands

log=logging.getLogger(__name__)

def bot_for(config):
    return Bot(config.token,session=AiohttpSession(
        api=TelegramAPIServer.from_base(config.api_base,is_local=True),
        limit=config.http_connections))

async def build(config):
    from .config import parse_admin_ids
    import os
    parse_admin_ids(os.getenv('ADMIN_IDS',''))
    pool=await connect(config)
    bot=bot_for(config)
    dp=Dispatcher()
    dp.message.outer_middleware(group_activation)
    dp.include_router(admin_router)
    dp.include_router(ping_router)
    dp.include_router(features_router)
    dp.include_router(router)
    slots=asyncio.Semaphore(config.concurrency)
    app=web.Application(client_max_size=2*1024*1024)
    async def health(request):
        async with pool.acquire() as c:
            await c.fetchval("SELECT 1")
        return web.json_response({"status":"ok"})
    async def webhook(request):
        if not hmac.compare_digest(request.headers.get("X-Telegram-Bot-Api-Secret-Token",""),config.secret):
            raise web.HTTPUnauthorized()
        try:
            update=Update.model_validate(await request.json(),context={"bot":bot})
        except (ValueError,TypeError):
            raise web.HTTPBadRequest()
        async with slots:
            await dp.feed_update(bot,update,pool=pool,config=config)
        return web.Response(text="OK")
    async def expire():
        while True:
            try:
                async with pool.acquire() as c:
                    await c.execute("DELETE FROM admin_actions WHERE expires_at<=now()")
                    await c.execute("DELETE FROM alert_outbox WHERE created_at < now()-interval '1 day'")
            except Exception:
                log.exception("Expired confirmation cleanup failed")
            await asyncio.sleep(3600)
    async def lifecycle(application):
        task=asyncio.create_task(expire())
        delivery=asyncio.create_task(delivery_worker(pool,bot))
        backup=asyncio.create_task(automatic_backup(config))
        menus=asyncio.create_task(sync_commands(bot,pool))
        try:
            yield
        finally:
            task.cancel()
            delivery.cancel()
            backup.cancel()
            menus.cancel()
            await asyncio.gather(task,delivery,backup,menus,return_exceptions=True)
            await bot.session.close()
            await pool.close()
    app.cleanup_ctx.append(lifecycle)
    app.router.add_get("/health",health)
    app.router.add_post("/webhook",webhook)
    return app

async def command(args,config):
    if args.command=="check-db":
        pool=await connect(config)
        await pool.close()
        print("PostgreSQL OK")
    else:
        bot=bot_for(config)
        try:
            if args.command=="status":
                info=await bot.get_webhook_info()
                print("Webhook:",info.url,"Pending:",info.pending_update_count,"Connections:",info.max_connections)
                return
            ok=await bot.set_webhook(
                f"http://127.0.0.1:{config.port}/webhook",
                max_connections=config.webhook_connections,
                secret_token=config.secret,
                allowed_updates=["message","my_chat_member","callback_query"],
                drop_pending_updates=False)
            print("Webhook registered:",ok)
        finally:
            await bot.session.close()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["serve","check-db","activate","status","mini"])
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    if args.command=="activate" and not args.confirm:
        parser.error("activate requires --confirm")
    config=Config.load(require_bot=args.command!="check-db")
    logging.basicConfig(level=logging.WARNING)
    if args.command=="serve":
        web.run_app(build(config),host="127.0.0.1",port=config.port,access_log=None)
    elif args.command=="mini":
        from .mini import serve
        serve(config)
    else:
        asyncio.run(command(args,config))

if __name__=="__main__":
    main()
