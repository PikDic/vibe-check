"""The owner's numbers and reviews."""

import csv
import io
import json
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import db as D
from .common import (
    KINDS,
    TZ,
    day,
    owner,
)
from .understand import ASPECTS, MOODS

router = APIRouter()


def held(r):
    """Sounds happy, may be serious, and nobody has checked it: "khana khake ulti ho gayi" must not raise the score."""
    return r["mood"] == "happy" and bool(r["serious"]) and not r["handled"] and not r["corrected"]


def out(r, talk=()):
    return {
        "case": r["case_state"] if r["case_state"] != "new" else "",
        "reachable": bool(r["wa"]),
        "ask_at": r["ask_at"],
        "talk": [
            {
                "id": t["id"],
                "who": t["who"],
                "text": t["text"],
                "at": t["at"],
                "audio": bool(t["audio"]),
                "sent": t["status"],
            }
            for t in talk
        ],
        "id": r["id"],
        "at": r["created"],
        "spot": r["spot"],
        "status": r["status"],
        "text": r["text"],
        "unsure": r["mood"] is not None and not r["corrected"] and r["sure"] is not None and r["sure"] < 0.6,
        "unclear": r["confidence"] is not None and r["confidence"] < 0.6,
        "mood": r["mood"],
        "topics": json.loads(r["topics"]),
        "serious": r["serious"],
        "phone": r["phone"],
        "handled": bool(r["handled"]),
        "corrected": bool(r["corrected"]),
        "audio": bool(r["audio"]),
        "face": bool(r["face"]),
        "shape": r["shape"],
        "note": r["note"],
        "share": bool(r["share"]),
    }


@router.get("/api/reviews")
def reviews(o=Depends(owner), days: int = 14, spot: int | None = None):
    days = min(max(days, 1), 90)
    today = datetime.fromtimestamp(time.time(), TZ).date()
    first = today - timedelta(days=days - 1)
    since = datetime.combine(first, datetime.min.time(), TZ).timestamp()
    q, a = ("and r.spot_id=?", [spot]) if spot else ("", [])
    with D.db() as c:
        rows = c.execute(
            f"select r.*, p.name spot from reviews r join spots p on p.id=r.spot_id where r.shop_id=? and r.created>=? {q} order by r.id desc",
            [o["id"], since, *a],
        ).fetchall()
        needs = c.execute(
            "select r.*, p.name spot from reviews r join spots p on p.id=r.spot_id where r.shop_id=? and r.handled=0 and r.case_state not in ('replied','asked') and (r.serious is not null or r.phone is not null or r.case_state='open') order by r.id desc limit 200",
            (o["id"],),
        ).fetchall()
        before = c.execute(
            f"select mood, topics, serious, handled, corrected from reviews r where r.shop_id=? and r.created>=? and r.created<? {q}",
            [o["id"], since - days * 86400, since, *a],
        ).fetchall()
        # The word list will miss some. Anything the model is sure is unhappy gets listened to as well.
        listen = c.execute(
            "select r.*, p.name spot from reviews r join spots p on p.id=r.spot_id where r.shop_id=? and r.handled=0 and r.serious is null and r.phone is null and r.case_state='' and r.mood='unhappy' and r.text is not null and (r.sure>=.7 or r.corrected=1) and r.created>=? order by r.id desc limit 50",
            (o["id"], time.time() - 7 * 86400),
        ).fetchall()
        waiting = c.execute(
            "select r.*, p.name spot from reviews r join spots p on p.id=r.spot_id where r.shop_id=? and r.case_state in ('replied','asked') order by r.id desc limit 100",
            (o["id"],),
        ).fetchall()
        won = c.execute(
            f"select count(*) cases, coalesce(sum(case_state='sorted'),0) sorted, coalesce(sum(exists(select 1 from talk t where t.review_id=r.id and t.who='shop')),0) answered from reviews r where r.shop_id=? and r.case_state not in ('','new') and r.mood!='happy' and r.created>=? {q}",
            [o["id"], since, *a],
        ).fetchone()
        talk = {}
        for t in c.execute(
            "select t.*, (select w.status from wa_out w where w.talk_id=t.id) status from talk t join reviews r on r.id=t.review_id where r.shop_id=? and t.heard=1 order by t.id",
            (o["id"],),
        ):
            talk.setdefault(t["review_id"], []).append(t)
        f = c.execute(
            "select count(*) opened, coalesce(sum(started),0) started, coalesce(sum(refused),0) refused, coalesce(sum(recorded),0) recorded, coalesce(sum(sent),0) sent, coalesce(sum(sent and started),0) voice, coalesce(sum(started and not sent),0) dropped from visits v join spots r on r.id=v.spot_id where r.shop_id=? and v.day>=?"
            + (" and v.spot_id=?" if spot else ""),
            [o["id"], first.isoformat(), *a],
        ).fetchone()
    by = {(first + timedelta(days=i)).isoformat(): dict.fromkeys(MOODS, 0) for i in range(days)}
    topics = {k: {"good": 0, "bad": 0} for k in ASPECTS}
    mood = dict.fromkeys(MOODS, 0)
    counted = [r for r in rows if not held(r)]
    before = [r for r in before if not held(r)]
    for r in counted:
        if r["mood"]:
            mood[r["mood"]] += 1
            by[day(r["created"])][r["mood"]] += 1
    for r in rows:
        for k, v in json.loads(r["topics"]).items():
            topics[k][v] += v == "bad" or not held(r)
    n = sum(mood.values())
    old = {k: 0 for k in ASPECTS}
    codes = {}
    for r in before:
        for k, v in json.loads(r["topics"]).items():
            old[k] += v == "bad"
    for r in counted:
        if r["mood"]:
            x = codes.setdefault(r["spot"], dict.fromkeys(MOODS, 0))
            x[r["mood"]] += 1
    return {
        "mood": mood,
        "count": n,
        "held": len(rows) - len(counted),
        "score": round(100 * (mood["happy"] + 0.5 * mood["mixed"]) / n) if n >= 5 else None,
        "funnel": dict(f),
        "before": {
            "count": sum(bool(r["mood"]) for r in before),
            "happy": sum(r["mood"] == "happy" for r in before),
            "bad": old,
        },
        "codes": codes,
        "topics": topics,
        "daily": [{"day": k, **v} for k, v in by.items()],
        "needs": [out(r, talk.get(r["id"], ())) for r in needs],
        "waiting": [out(r, talk.get(r["id"], ())) for r in waiting],
        "won": dict(won),
        "listen": [out(r) for r in listen],
        "reviews": [out(r, talk.get(r["id"], ())) for r in rows[:300]],
    }


class Fix(BaseModel):
    handled: bool | None = None
    note: str | None = Field(None, max_length=200)
    mood: str | None = None
    topics: dict[str, str] | None = None


@router.patch("/api/reviews/{i}")
def fix(i: int, b: Fix, o=Depends(owner)):
    s, a = [], []
    if b.handled is not None:
        s.append("handled=?")
        a.append(int(b.handled))
    if b.note is not None:
        s.append("note=?")
        a.append(b.note.strip())
    if b.mood is not None:
        if b.mood not in MOODS:
            raise HTTPException(422, "Unknown mood.")
        s += ["mood=?", "corrected=1"]
        a.append(b.mood)
    if b.topics is not None:
        if any(k not in ASPECTS or v not in ("good", "bad") for k, v in b.topics.items()):
            raise HTTPException(422, "Unknown topic.")
        s += ["topics=?", "corrected=1"]
        a.append(json.dumps(b.topics))
    if not s:
        raise HTTPException(422, "Nothing to change.")
    with D.db() as c:
        if (
            b.handled
            and c.execute(
                "select 1 from reviews where id=? and shop_id=? and wa is not null and mood!='happy' and case_state in ('open','replied','asked')",
                (i, o["id"]),
            ).fetchone()
        ):
            raise HTTPException(
                409, "Only the customer can close this one. Answer them, and we will ask if it is sorted."
            )
        if not c.execute(
            f"update reviews set {','.join(dict.fromkeys(s))} where id=? and shop_id=?", [*a, i, o["id"]]
        ).rowcount:
            raise HTTPException(404, "Not found.")
    return {"ok": True}


@router.get("/api/reviews/{i}/audio")
def audio(i: int, o=Depends(owner)):
    with D.db() as c:
        r = c.execute("select audio from reviews where id=? and shop_id=?", (i, o["id"])).fetchone()
    p = D.DATA / "audio" / r["audio"] if r and r["audio"] else None
    if not p or not p.exists():
        raise HTTPException(404, "This recording has been deleted.")
    mt = next((m for _, e, m in KINDS if e == p.suffix[1:]), "audio/mp4")
    return FileResponse(p, media_type=mt, headers={"Cache-Control": "private, no-store"})


@router.get("/api/export.csv")
def export(o=Depends(owner)):
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["time", "code", "words", "mood", "topics", "corrected_by_owner", "phone"])
    safe = lambda v: "'" + v if v and v[0] in "=+-@\t\r" else v or ""  # spreadsheets run cells that start with these
    with D.db() as c:
        for r in c.execute(
            "select r.*, p.name spot from reviews r join spots p on p.id=r.spot_id where r.shop_id=? order by r.id",
            (o["id"],),
        ):
            w.writerow(
                [
                    datetime.fromtimestamp(r["created"], TZ).strftime("%Y-%m-%d %H:%M"),
                    safe(r["spot"]),
                    safe(r["text"]),
                    r["mood"] or "",
                    " ".join(f"{k}:{v}" for k, v in json.loads(r["topics"]).items()),
                    r["corrected"],
                    safe(r["phone"]),
                ]
            )
    return PlainTextResponse(
        b.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=vibecheck.csv"}
    )
