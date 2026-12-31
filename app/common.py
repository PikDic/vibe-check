"""Shared by every route file: sign-in, limits, and who is asking."""

import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request

from . import db as D

TZ = ZoneInfo("Asia/Kolkata")
STATIC = Path(__file__).parent / "static"
MAX_BYTES = 1_500_000
KINDS = [
    (b"\x1aE\xdf\xa3", "webm", "audio/webm"),
    (b"OggS", "ogg", "audio/ogg"),
    (b"RIFF", "wav", "audio/wav"),
    (b"ID3", "mp3", "audio/mpeg"),
]


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_pw(pw, h):
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(h.split(":")[0])), h)


NOBODY = hash_pw(secrets.token_hex(8))
_tries: dict = {}


def slow_down(key, limit, window):
    now = time.time()
    q = [t for t in _tries.get(key, []) if t > now - window]
    if len(q) >= limit:
        raise HTTPException(429, "Too many tries. Please wait a few minutes.")
    q.append(now)
    _tries[key] = q
    if len(_tries) > 20000:
        _tries.clear()


def day(t):
    return datetime.fromtimestamp(t, TZ).date().isoformat()


def ip(req):
    return req.client.host if req.client else "?"


def https(req):
    return req.url.scheme == "https"


def base(req):
    return os.environ.get("PUBLIC_URL", str(req.base_url)).rstrip("/")


def owner(req: Request):
    t = req.cookies.get("vc_session")
    if t:
        with D.db() as c:
            r = c.execute(
                "select u.id uid, u.login, s.* from sessions x join users u on u.id=x.user_id join shops s on s.id=u.shop_id where x.token=? and x.expires>?",
                (sha(t), time.time()),
            ).fetchone()
        if r:
            return r
    raise HTTPException(401, "Please log in.")


def start_session(c, uid, req, res):
    t = secrets.token_urlsafe(32)
    c.execute("insert into sessions values(?,?,?)", (sha(t), uid, time.time() + 60 * 86400))
    res.set_cookie("vc_session", t, max_age=60 * 86400, httponly=True, samesite="lax", secure=https(req))


def spot_by_code(c, code):
    r = c.execute(
        "select p.id spot_id, p.shop_id, p.question, s.name shop, s.google_url, s.keep_days from spots p join shops s on s.id=p.shop_id where p.code=? and p.active=1",
        (code,),
    ).fetchone()
    if not r:
        raise HTTPException(404, "This code is not in use any more.")
    return r


def device(req, res):
    d = req.cookies.get("vc_device")
    if not d or not re.fullmatch(r"[\w-]{20,40}", d):
        d = secrets.token_urlsafe(18)
        res.set_cookie("vc_device", d, max_age=180 * 86400, httponly=True, samesite="lax", secure=https(req))
    return sha(d)[:24]
