from datetime import datetime, timezone
from html import escape
import os
from aiogram.types import InlineKeyboardButton as Button, InlineKeyboardMarkup, BufferedInputFile
from .i18n import tr, display_value

PAGE_SIZE = 5

def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[list(row) for row in rows])

def button(lang, label, data):
    return Button(text=tr(lang,label),callback_data=data,style={"history_button":"primary","export_button":"success","sub_check":"success"}.get(label))

def back(lang):
    return kb((button(lang,"home_button","ui:home"),))

def home_text(lang):
    return tr(lang,"home")

def support_button(lang):
    support=os.getenv("SUPPORT_URL","").strip()
    if not support.startswith("https://"):
        support="https://t.me/oedutg"
    return Button(text=tr(lang,"support_button"),url=support,style="primary")

def privacy_keys(lang):
    rows=[(support_button(lang),)]
    rows.append((button(lang,"history_button","ui:h:0"),))
    rows.append((button(lang,"home_button","ui:home"),))
    return kb(*rows)

def add_group_keys(lang,username):
    return kb((Button(text=tr(lang,"add_group"),url=f"https://t.me/{username}?startgroup=true",style="success"),),
              (support_button(lang),),
              (button(lang,"home_button","ui:home"),))

def home(lang,username):
    rows=[(Button(text=tr(lang,"add_group"),url=f"https://t.me/{username}?startgroup=true",style="success"),),
          (button(lang,"history_button","ui:h:0"),),
          (button(lang,"language_button","ui:langs"),button(lang,"privacy_button","ui:privacy")),
          (button(lang,"help_button","ui:help"),),
          (support_button(lang),)]
    return kb(*rows)

def history_line(lang,r):
    date=datetime.fromtimestamp(r["observed_at"],timezone.utc).strftime("%d/%m/%Y, %H:%M:%S UTC")
    return (f"▫️ <b>{escape(tr(lang,r['field']))}</b> · {date}{(' · '+tr(lang,'legacy_label')) if r['legacy'] else ''}\n"
            f"⬅️ <b>{tr(lang,'before')}:</b> {escape(display_value(lang,r['field'],r['before_value']))}\n"
            f"➡️ <b>{tr(lang,'after')}:</b> {escape(display_value(lang,r['field'],r['after_value']))}")

async def page(pool, uid, lang, number):
    number=max(0,min(number,10000))
    async with pool.acquire() as c:
        rows=await c.fetch("SELECT field,before_value,after_value,observed_at,legacy FROM own_history_records WHERE user_id=$1 ORDER BY observed_at DESC,legacy,id DESC LIMIT $2 OFFSET $3",uid,PAGE_SIZE+1,number*PAGE_SIZE)
        snapshot=await c.fetchval("SELECT EXISTS(SELECT 1 FROM legacy_profiles WHERE user_id=$1)",uid)
    nav=[]
    if number: nav.append(button(lang,"prev",f"ui:h:{number-1}"))
    if len(rows)>PAGE_SIZE: nav.append(button(lang,"next",f"ui:h:{number+1}"))
    keys=[tuple(nav)] if nav else []
    if rows or snapshot: keys.append((button(lang,"export_button","ui:export"),))
    keys.append((button(lang,"home_button","ui:home"),))
    title=f"<b>{tr(lang,'history_title')}</b>\n{tr(lang,'page',page=number+1)}"
    text=title+"\n\n"+("\n\n".join(history_line(lang,r) for r in rows[:PAGE_SIZE]) if rows else tr(lang,"empty"))
    return text,kb(*keys)

async def export_history(pool,uid,lang):
    async with pool.acquire() as c:
        rows=await c.fetch("SELECT field,before_value,after_value,observed_at,legacy FROM own_history_records WHERE user_id=$1 ORDER BY observed_at DESC,legacy,id DESC LIMIT 5000",uid)
        snapshot=await c.fetchrow("SELECT first_name,last_name,username,seen_at FROM legacy_profiles WHERE user_id=$1",uid)
    if not rows and not snapshot: return None
    blocks=[f"{tr(lang,r['field'])} · {datetime.fromtimestamp(r['observed_at'],timezone.utc):%Y-%m-%d %H:%M UTC}\n{tr(lang,'before')}: {display_value(lang,r['field'],r['before_value'])}\n{tr(lang,'after')}: {display_value(lang,r['field'],r['after_value'])}" for r in rows]
    if snapshot:
        blocks.insert(0,tr(lang,"legacy_snapshot")+"\n"+"\n".join(f"{tr(lang,k)}: {snapshot[k] or '—'}" for k in ("first_name","last_name","username")))
    return BufferedInputFile("\n\n".join(blocks).encode(),filename="history.txt")
