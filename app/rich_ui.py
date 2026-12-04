"""Rich menu rendering; keep regular inline callback keyboards and safe fallback."""
import logging
import re
from aiogram.types import InputRichMessage
from aiogram.exceptions import TelegramBadRequest, TelegramNotFound

log=logging.getLogger(__name__)

def rich_html(text):
    # All input is trusted template HTML with dynamic values already escaped.
    lines=text.split("\n")
    blocks=[]
    if re.fullmatch(r"[^<>]*<b>[^<>]+</b>",lines[0]):
        heading=lines.pop(0).replace("<b>","").replace("</b>","")
        blocks.extend([f"<h2>{heading}</h2>","<hr/>"])
    for part in "\n".join(lines).strip().split("\n\n"):
        if not part.strip():
            continue
        rows=part.split("\n")
        if all(row.startswith("• ") for row in rows):
            blocks.append("<ul>"+"".join("<li>"+row[2:]+"</li>" for row in rows)+"</ul>")
        elif all(re.match(r"^\d+\. ",row) for row in rows):
            blocks.append("<ol>"+"".join("<li>"+re.sub(r"^\d+\. ","",row)+"</li>" for row in rows)+"</ol>")
        else:
            blocks.append("<p>"+"<br>".join(rows)+"</p>")
    return "".join(blocks) or "<p>—</p>"

def content(text):
    return InputRichMessage(html=rich_html(text),skip_entity_detection=True)

async def answer_menu(m,text,reply_markup=None,protect_content=True):
    try:
        return await m.answer_rich(content(text),reply_markup=reply_markup,protect_content=protect_content)
    except (TelegramBadRequest,TelegramNotFound):
        log.warning("Rich menu rejected; falling back to regular message")
        return await m.answer(text,parse_mode="HTML",reply_markup=reply_markup,protect_content=protect_content)

async def edit_menu(m,text,reply_markup):
    try:
        return await m.edit_text(rich_message=content(text),parse_mode=None,reply_markup=reply_markup)
    except (TelegramBadRequest,TelegramNotFound) as exc:
        if "message is not modified" in str(exc).lower():
            return
        log.warning("Rich edit rejected; falling back to regular edit")
    try:
        return await m.edit_text(text,parse_mode="HTML",reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise

def editable_menu(m):
    return m.text is not None or getattr(m,"rich_message",None) is not None
