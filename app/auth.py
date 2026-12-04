"""Validate Telegram Mini App initData. Never trust initDataUnsafe or a supplied user ID."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

def verified_user(raw,token,now=None,max_age=600):
    if not isinstance(raw,str) or not raw or len(raw)>16384:
        raise ValueError("Invalid initData")
    pairs=parse_qsl(raw,keep_blank_values=True,strict_parsing=True,max_num_fields=32)
    data=dict(pairs)
    if len(data)!=len(pairs): raise ValueError("Duplicate field")
    received=data.pop("hash","")
    check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    secret=hmac.new(b"WebAppData",token.encode(),hashlib.sha256).digest()
    expected=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,received): raise ValueError("Bad signature")
    now=int(time.time()) if now is None else now
    issued=int(data["auth_date"])
    if issued>now+30 or now-issued>max_age: raise ValueError("Expired initData")
    user=json.loads(data["user"])
    uid=user["id"]
    if type(uid) is not int or not 0<uid<2**63: raise ValueError("Invalid user")
    return uid
