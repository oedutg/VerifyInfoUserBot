import os
from pathlib import Path
from aiohttp import web
from .auth import verified_user
from .db import connect

async def build_mini(config):
    pool=await connect(config)
    app=web.Application(client_max_size=32768)
    async def cleanup(app):
        yield
        await pool.close()
    app.cleanup_ctx.append(cleanup)

    async def index(request):
        return web.FileResponse(Path(__file__).with_name("web")/"index.html",headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})

    async def own_history(request):
        try:
            payload=await request.json()
            uid=verified_user(payload["initData"],config.token)
            offset=payload.get("offset",0)
            if type(offset) is not int or not 0<=offset<=50000: raise ValueError()
        except (ValueError,KeyError,TypeError,AttributeError):
            raise web.HTTPUnauthorized()
        async with pool.acquire() as c:
            rows=await c.fetch("SELECT field,before_value,after_value,observed_at FROM own_history_records WHERE user_id=$1 ORDER BY observed_at DESC,legacy,id DESC LIMIT 51 OFFSET $2",uid,offset)
        return web.json_response({"rows":[dict(r) for r in rows[:50]],"more":len(rows)>50},headers={"Cache-Control":"no-store"})
    app.router.add_get("/",index)
    app.router.add_post("/api/history",own_history)
    return app

def serve(config):
    port=int(os.getenv("MINI_APP_PORT","8082"))
    if not 1<=port<=65535 or port==config.port: raise ValueError("Invalid Mini App port")
    web.run_app(build_mini(config),host="127.0.0.1",port=port,access_log=None)
