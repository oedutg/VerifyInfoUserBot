"""Private local PostgreSQL backup; optional mounted off-host destination."""
import asyncio
import os
import stat
import tempfile
from datetime import datetime,timezone
from pathlib import Path

lock=asyncio.Lock()

def secure_dir(path):
    path=Path(path).expanduser()
    if not path.is_absolute(): raise ValueError("absolute backup directory required")
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:
        raise ValueError("backup directory must be private and owned by operator")
    return path

async def run(*args,env=None):
    p=await asyncio.create_subprocess_exec(*args,env=env,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
    try:
        code=await asyncio.wait_for(p.wait(),timeout=300)
    except BaseException:
        if p.returncode is None:
            p.kill()
            await p.wait()
        raise
    if code: raise RuntimeError("backup utility failed")

async def create_backup(config):
    async with lock:
        root=secure_dir(os.getenv("BACKUP_DIR","/root/VerifyInfoUserBot-backups"))
        fd,name=tempfile.mkstemp(prefix=".dump-",dir=root)
        os.close(fd)
        temp=Path(name)
        final=root/("verifyinfo-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".dump")
        env=dict(os.environ)
        env.pop("BOT_TOKEN",None)
        env.pop("WEBHOOK_SECRET",None)
        env["PGDATABASE"]=config.database_url
        try:
            await run("pg_dump","-w","-Fc","-f",str(temp),env=env)
            await run("pg_restore","-l",str(temp))
            temp.replace(final)
            return final
        finally:
            temp.unlink(missing_ok=True)

async def automatic(config):
    import logging
    log=logging.getLogger(__name__)
    try:
        hours=float(os.getenv("BACKUP_INTERVAL_HOURS","0"))
    except ValueError:
        log.warning("Invalid BACKUP_INTERVAL_HOURS")
        return
    if hours<=0: return
    hours=max(1,hours)
    while True:
        try: await create_backup(config)
        except Exception as exc: log.warning("Automatic backup failed: %s",type(exc).__name__)
        await asyncio.sleep(hours*3600)
