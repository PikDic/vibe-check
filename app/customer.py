"""What a customer's phone calls: open, record, change their mind."""

import re
import secrets
import time
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from . import db as D
from . import jobs
from .common import (
    KINDS,
    MAX_BYTES,
    base,
    day,
    device,
    ip,
    sha,
    spot_by_code,
)
from .understand import MOODS

router = APIRouter()


@router.get("/api/r/{code}")
def open_code(code: str, req: Request, res: Response, k: str = "", preview: bool = False):
    with D.db() as c:
        s = spot_by_code(c, code)
        now = time.time()
        d = None if preview else device(req, res)
        if not preview:
            c.execute(
                "insert or ignore into visits(device,spot_id,day,created) values(?,?,?,?)",
                (d, s["spot_id"], day(now), now),
            )
        if k:
            c.execute("update asks set opened=1 where token=? and shop_id=?", (k, s["shop_id"]))
        done = [
            dict(r)
            for r in c.execute("select topic, did from fixes where shop_id=? order by id desc limit 2", (s["shop_id"],))
        ]
    return {
        "shop": s["shop"],
        "question": s["question"],
        "fixes": done,
        "google_url": s["google_url"],
        "keep_days": s["keep_days"],
        "url": f"{base(req)}/r/{code}",
    }


@router.post("/api/r/{code}")
async def send(
    code: str,
    req: Request,
    res: Response,
    audio: UploadFile | None = File(None),
    face: str | None = Form(None),
    k: str = Form(""),
):
    if (audio is None) == (face is None):
        raise HTTPException(422, "Send a voice clip or a face.")
    if face is not None and face not in MOODS:
        raise HTTPException(422, "Unknown face.")
    d = device(req, res)
    now = time.time()
    who = sha(ip(req) + str(D.DATA))[:24]
    name = None
    with D.db() as c:
        s = spot_by_code(c, code)
        # Customers on the shop's wifi share one address, so the tight limit is per phone and the loose one per address.
        n_dev = c.execute(
            "select count(*) from reviews where device=? and shop_id=? and created>?", (d, s["shop_id"], now - 600)
        ).fetchone()[0]
        n_ip = c.execute(
            "select count(*) from reviews where ip=? and shop_id=? and created>?", (who, s["shop_id"], now - 600)
        ).fetchone()[0]
    if n_dev >= 3 or n_ip >= 40:
        raise HTTPException(429, "You have already sent a few. Please try again later.")
    if audio is not None:
        blob = await audio.read(MAX_BYTES + 1)
        if len(blob) > MAX_BYTES:
            raise HTTPException(413, "That recording is too long.")
        ext = next((e for m, e, _ in KINDS if blob.startswith(m)), "mp4" if blob[4:8] == b"ftyp" else None)
        if not ext:
            raise HTTPException(415, "That is not a voice recording.")
        name = f"{secrets.token_hex(16)}.{ext}"
        (D.DATA / "audio" / name).write_bytes(blob)
    token = secrets.token_urlsafe(18)
    with D.db() as c:
        ask = c.execute("select id from asks where token=? and shop_id=?", (k, s["shop_id"])).fetchone() if k else None
        if ask:
            c.execute("update asks set answered=1 where id=?", (ask["id"],))
        c.execute(
            "insert into reviews(ask_id,token,shop_id,spot_id,device,ip,created,audio,face,status,mood,by) values(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ask["id"] if ask else None,
                token,
                s["shop_id"],
                s["spot_id"],
                d,
                who,
                now,
                name,
                face,
                "pending" if name else "done",
                face,
                "customer" if face else None,
            ),
        )
        c.execute("update visits set sent=1 where device=? and spot_id=? and day=?", (d, s["spot_id"], day(now)))
    jobs.wake.set()
    return {"token": token}


class Step(BaseModel):
    step: Literal["started", "refused", "recorded"]


@router.post("/api/r/{code}/step")
def step(code: str, b: Step, req: Request, res: Response):
    """Where people drop off. A yes/no per phone per day, nothing more."""
    with D.db() as c:
        s = spot_by_code(c, code)
        c.execute(
            f"update visits set {b.step}=1 where device=? and spot_id=? and day=?",
            (device(req, res), s["spot_id"], day(time.time())),
        )
    return {"ok": True}


class Phone(BaseModel):
    phone: str = Field(max_length=20)


@router.post("/api/sent/{token}/phone")
def leave_phone(token: str, b: Phone):
    p = re.sub(r"[^\d+]", "", b.phone)
    if not re.fullmatch(r"\+?\d{10,13}", p):
        raise HTTPException(422, "Please check the number.")
    with D.db() as c:
        r = c.execute(
            "select id,phone,phone_changes from reviews where token=? and created>?", (token, time.time() - 3600)
        ).fetchone()
        if not r:
            raise HTTPException(404, "Not found.")
        if r["phone"] == p:
            return {"ok": True}
        if r["phone_changes"] >= 3:
            raise HTTPException(429, "The number has been changed too many times.")
        c.execute(
            "update reviews set phone=?, phone_changes=phone_changes+1, handled=0, alerted=0 where id=?", (p, r["id"])
        )
    jobs.wake.set()
    return {"ok": True}


class Share(BaseModel):
    share: bool


@router.post("/api/sent/{token}/share")
def allow_share(token: str, b: Share):
    """The customer lets the shop post their words. Off unless they turn it on."""
    with D.db() as c:
        if not c.execute("update reviews set share=? where token=?", (int(b.share), token)).rowcount:
            raise HTTPException(404, "Not found.")
    return {"ok": True}


@router.delete("/api/sent/{token}")
def take_back(token: str):
    with D.db() as c:
        r = c.execute("select id,audio from reviews where token=?", (token,)).fetchone()
        if not r:
            raise HTTPException(404, "Not found.")
        c.execute("delete from reviews where id=?", (r["id"],))
    if r["audio"]:
        (D.DATA / "audio" / r["audio"]).unlink(missing_ok=True)
    return {"ok": True}
