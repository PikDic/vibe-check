"""Codes, personal links, fixes and praise."""

import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import db as D
from .common import (
    base,
    owner,
)
from .understand import ASPECTS

router = APIRouter()


class Spot(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    question: str = Field("", max_length=60)


@router.post("/api/spots")
def add_spot(b: Spot, o=Depends(owner)):
    with D.db() as c:
        if c.execute("select count(*) from spots where shop_id=? and active=1", (o["id"],)).fetchone()[0] >= 50:
            raise HTTPException(422, "That is the most codes one shop can have.")
        code = secrets.token_hex(4)
        i = c.execute(
            "insert into spots(shop_id,name,code,question) values(?,?,?,?)",
            (o["id"], b.name.strip(), code, b.question.strip()),
        ).lastrowid
    return {"id": i, "name": b.name.strip(), "code": code}


@router.put("/api/spots/{i}")
def edit_spot(i: int, b: Spot, o=Depends(owner)):
    with D.db() as c:
        if not c.execute(
            "update spots set name=?, question=? where id=? and shop_id=? and active=1",
            (b.name.strip(), b.question.strip(), i, o["id"]),
        ).rowcount:
            raise HTTPException(404, "Not found.")
    return {"ok": True}


class Ask(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    spot: int


@router.post("/api/asks")
def add_ask(b: Ask, req: Request, o=Depends(owner)):
    """A personal link for one customer. Their phone number is typed into WhatsApp, never here."""
    with D.db() as c:
        s = c.execute("select id, code from spots where id=? and shop_id=? and active=1", (b.spot, o["id"])).fetchone()
        if not s:
            raise HTTPException(404, "Not found.")
        if (
            c.execute(
                "select count(*) from asks where shop_id=? and created>?", (o["id"], time.time() - 86400)
            ).fetchone()[0]
            >= 300
        ):
            raise HTTPException(429, "That is 300 links today. Please try tomorrow.")
        k = secrets.token_urlsafe(6)
        c.execute(
            "insert into asks(shop_id,spot_id,name,token,created) values(?,?,?,?,?)",
            (o["id"], s["id"], b.name.strip(), k, time.time()),
        )
    return {"link": f"{base(req)}/w/{s['code']}?k={k}"}


@router.get("/api/asks")
def asks(req: Request, o=Depends(owner)):
    with D.db() as c:
        rows = c.execute(
            "select a.*, p.code from asks a join spots p on p.id=a.spot_id where a.shop_id=? order by a.id desc limit 100",
            (o["id"],),
        ).fetchall()
        t = c.execute(
            "select count(*) sent, coalesce(sum(opened),0) opened, coalesce(sum(answered),0) answered from asks where shop_id=? and created>?",
            (o["id"], time.time() - 30 * 86400),
        ).fetchone()
    return {
        "month": dict(t),
        "asks": [
            {
                "id": r["id"],
                "name": r["name"] or "Name deleted",
                "at": r["created"],
                "opened": bool(r["opened"]),
                "answered": bool(r["answered"]),
                "link": f"{base(req)}/w/{r['code']}?k={r['token']}",
            }
            for r in rows
        ],
    }


class Done(BaseModel):
    topic: str
    did: str = Field(min_length=3, max_length=90)


@router.get("/api/fixes")
def fixes(o=Depends(owner)):
    """Each fix with the complaints about its topic in the 14 days before it and in up to 14 days since."""
    span = 14 * 86400

    def count(c, topic, start, end):
        r = c.execute(
            "select count(*) n, coalesce(sum(json_extract(topics,'$.'||?)='bad'),0) bad from reviews where shop_id=? and mood is not null and created>=? and created<?",
            (topic, o["id"], start, end),
        ).fetchone()
        return {"n": r["n"], "bad": r["bad"]}

    with D.db() as c:
        rows = c.execute(
            "select id, topic, did, created from fixes where shop_id=? order by id desc limit 20", (o["id"],)
        ).fetchall()
        return [
            {
                **dict(r),
                "before": count(c, r["topic"], r["created"] - span, r["created"]),
                "since": count(c, r["topic"], r["created"], r["created"] + span),
            }
            for r in rows
        ]


@router.post("/api/fixes")
def add_fix(b: Done, o=Depends(owner)):
    if b.topic not in ASPECTS:
        raise HTTPException(422, "Unknown topic.")
    with D.db() as c:
        c.execute(
            "insert into fixes(shop_id,topic,did,created) values(?,?,?,?)",
            (o["id"], b.topic, b.did.strip(), time.time()),
        )
    return {"ok": True}


@router.delete("/api/fixes/{i}")
def drop_fix(i: int, o=Depends(owner)):
    with D.db() as c:
        if not c.execute("delete from fixes where id=? and shop_id=?", (i, o["id"])).rowcount:
            raise HTTPException(404, "Not found.")
    return {"ok": True}


@router.get("/api/praise")
def praise(o=Depends(owner)):
    """Happy words whose speaker said yes to sharing. Nothing else can become a picture."""
    with D.db() as c:
        return [
            {"id": r["id"], "text": r["text"], "shape": r["shape"], "at": r["created"]}
            for r in c.execute(
                "select * from reviews where shop_id=? and share=1 and mood='happy' and serious is null and status='done' and text is not null order by id desc limit 60",
                (o["id"],),
            )
        ]


@router.delete("/api/spots/{i}")
def drop_spot(i: int, o=Depends(owner)):
    with D.db() as c:
        if not c.execute("update spots set active=0 where id=? and shop_id=?", (i, o["id"])).rowcount:
            raise HTTPException(404, "Not found.")
    return {"ok": True}
