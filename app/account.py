"""Opening a shop, logging in, settings."""

import re
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import alerts, whatsapp
from . import db as D
from .common import (
    NOBODY,
    base,
    check_pw,
    hash_pw,
    ip,
    owner,
    sha,
    slow_down,
    start_session,
)

router = APIRouter()


class Signup(BaseModel):
    shop: str = Field(min_length=1, max_length=60)
    login: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=8, max_length=200)


class Login(BaseModel):
    login: str = Field(max_length=80)
    password: str = Field(max_length=200)


@router.post("/api/signup")
def signup(b: Signup, req: Request, res: Response):
    slow_down(("signup", ip(req)), 10, 3600)
    login, shop = b.login.strip().lower(), b.shop.strip()
    if not shop or len(login) < 3:
        raise HTTPException(422, "Please fill in every box.")
    h = hash_pw(b.password)
    with D.db() as c:
        if c.execute("select 1 from users where login=?", (login,)).fetchone():
            raise HTTPException(409, "That login is taken.")
        sid = c.execute("insert into shops(name,created) values(?,?)", (shop, time.time())).lastrowid
        uid = c.execute("insert into users(login,pw,shop_id) values(?,?,?)", (login, h, sid)).lastrowid
        c.execute("insert into spots(shop_id,name,code) values(?,?,?)", (sid, "Counter", secrets.token_hex(4)))
        start_session(c, uid, req, res)
    return {"ok": True}


@router.post("/api/login")
def login(b: Login, req: Request, res: Response):
    slow_down(("login", ip(req), b.login.strip().lower()), 8, 600)
    with D.db() as c:
        u = c.execute("select * from users where login=?", (b.login.strip().lower(),)).fetchone()
        if not check_pw(b.password, u["pw"] if u else NOBODY) or not u:
            raise HTTPException(401, "Wrong login or password.")
        start_session(c, u["id"], req, res)
    return {"ok": True}


@router.post("/api/logout")
def logout(req: Request, res: Response):
    with D.db() as c:
        c.execute("delete from sessions where token=?", (sha(req.cookies.get("vc_session", "")),))
    res.delete_cookie("vc_session")
    return {"ok": True}


@router.get("/api/me")
def me(req: Request, o=Depends(owner)):
    with D.db() as c:
        spots = [
            dict(r)
            for r in c.execute(
                "select id,name,code,question from spots where shop_id=? and active=1 order by id", (o["id"],)
            )
        ]
    return {
        "shop": o["name"],
        "google_url": o["google_url"],
        "keep_days": o["keep_days"],
        "alert_email": o["alert_email"],
        "alerts_ready": alerts.ready(),
        "spots": spots,
        "whatsapp": whatsapp.ready(),
        "whatsapp_linked": bool(o["owner_wa"]),
        "base": base(req),
    }


class Settings(BaseModel):
    shop: str = Field(min_length=1, max_length=60)
    google_url: str = Field("", max_length=300)
    keep_days: int = Field(30, ge=1, le=180)
    alert_email: str = Field("", max_length=120, pattern=r"^$|^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


@router.put("/api/settings")
def settings(b: Settings, o=Depends(owner)):
    g = b.google_url.strip()
    if g and not re.match(
        r"https://([\w-]+\.)*(google\.(com|[a-z]{2}|co\.[a-z]{2}|com\.[a-z]{2})|goo\.gl|g\.page)/", g
    ):
        raise HTTPException(
            422, "Please paste your Google review link. It starts with https://g.page or https://maps.app.goo.gl."
        )
    with D.db() as c:
        c.execute(
            "update shops set name=?, google_url=?, keep_days=?, alert_email=? where id=?",
            (b.shop.strip(), g, b.keep_days, b.alert_email, o["id"]),
        )
    return {"ok": True}
