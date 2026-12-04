"""Offline validation and explicit one-time Serverless archive import."""
import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
from .i18n import language

FIELDS={
    "first name":"first_name","nome":"first_name","nombre":"first_name",
    "last name":"last_name","sobrenome":"last_name","apellido":"last_name",
    "username":"username","usuario":"username","photo":"photo","foto":"photo",
    "profile photo":"photo","foto de perfil":"photo",
}
def integer(value,negative=False):
    if isinstance(value,bool) or not isinstance(value,(int,str)):
        raise ValueError("Invalid integer")
    n=int(value)
    if not -2**63<n<2**63 or (n>=0 if negative else n<=0):
        raise ValueError("Invalid ID or timestamp")
    return n

def stamp(value):
    if value in (0,"0",None): return 0
    n=integer(value)
    if n>253402300799: raise ValueError("Invalid epoch seconds")
    return n

def clean(value):
    if value is None: return ""
    if not isinstance(value,str) or "\x00" in value or len(value)>4096:
        raise ValueError("Invalid text value")
    return value

def read_rows(folder,name):
    rows=json.loads((folder/(name+".json")).read_text(encoding="utf-8"))
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        raise ValueError(name+": expected array of objects")
    return rows

def load(folder):
    users={}
    for r in read_rows(folder,"users"):
        uid=integer(r["userId"])
        if uid in users: raise ValueError("Duplicate user ID")
        users[uid]=(uid,clean(r.get("firstName")),clean(r.get("lastName")),clean(r.get("username")),stamp(r.get("updatedAt")),language(r.get("lang")))
    history={}
    for r in read_rows(folder,"history"):
        hid=integer(r["id"])
        if hid in history: raise ValueError("Duplicate history ID")
        field=FIELDS[clean(r["field"]).strip().casefold()]
        old,new=("present","updated") if field=="photo" else (clean(r.get("beforeVal")),clean(r.get("afterVal")))
        history[hid]=(hid,integer(r["userId"]),field,old,new,stamp(r["changedAt"]))
    groups={}
    for r in read_rows(folder,"groups"):
        cid=integer(r["chatId"],negative=True)
        if cid in groups: raise ValueError("Duplicate group ID")
        groups[cid]=(cid,language(r.get("lang")))
    return users,history,groups

async def apply(data):
    from .config import Config
    from .db import connect
    users,history,groups=data
    pool=await connect(Config.load(require_bot=False))
    try:
        async with pool.acquire() as c,c.transaction():
            marker=await c.fetchval("INSERT INTO completed_migrations(name) VALUES('serverless_v1') ON CONFLICT DO NOTHING RETURNING name")
            if not marker:
                print("Migration already completed; no records changed.")
                return
            all_uids=set(users)|{r[1] for r in history.values()}
            for uid in sorted(all_uids):
                await c.execute("SELECT pg_advisory_xact_lock($1)",uid)
            excluded={r["user_id"] for r in await c.fetch("SELECT user_id FROM monitoring_exclusions UNION SELECT user_id FROM removal_requests")}
            profiles=[r[:5] for uid,r in users.items() if uid not in excluded]
            changes=[r for r in history.values() if r[1] not in excluded]
            prefs=[(uid,r[5]) for uid,r in users.items() if uid not in excluded]
            await c.executemany("INSERT INTO legacy_profiles(user_id,first_name,last_name,username,seen_at) VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING",profiles)
            await c.executemany("INSERT INTO legacy_changes(id,user_id,field,before_value,after_value,observed_at) VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING",changes)
            await c.executemany("INSERT INTO user_settings(user_id,lang) VALUES($1,$2) ON CONFLICT DO NOTHING",prefs)
            await c.executemany("INSERT INTO groups(chat_id,lang,enabled) VALUES($1,$2,false) ON CONFLICT DO NOTHING",list(groups.values()))
        print("Migration committed.")
        async with pool.acquire() as c:
            print("Legacy profiles:",await c.fetchval("SELECT count(*) FROM legacy_profiles"))
            print("Legacy changes:",await c.fetchval("SELECT count(*) FROM legacy_changes"))
            print("Total groups:",await c.fetchval("SELECT count(*) FROM groups"))
        print("Excluded users skipped:",len(all_uids & excluded))
    finally:
        await pool.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    try:
        data=load(args.folder)
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.exit(1,"Validation failed ("+type(exc).__name__+"); no data imported.\n")
    print("Profiles:",len(data[0]),"Changes:",len(data[1]),"Groups:",len(data[2]))
    print("Fields:",dict(Counter(r[2] for r in data[1].values())))
    if args.apply:
        asyncio.run(apply(data))
    else:
        print("Dry run only. Database unchanged.")

if __name__=="__main__":
    main()
