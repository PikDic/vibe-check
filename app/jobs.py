"""One background thread: transcribes new reviews, and deletes old recordings and phone numbers."""

import json
import logging
import os
import threading
import time

from . import alerts, speech
from . import db as D
from .understand import understand

log = logging.getLogger("vibecheck")
wake = threading.Event()
TRIES = 6  # 30 s, 2 min, 8 min, 32 min, 2 h between them
UNCLEAR = float(os.environ.get("VIBE_UNCLEAR", "0.5"))


def process(r):
    from . import whatsapp

    if not r["audio"]:  # typed on WhatsApp
        u = understand(r["text"])
        return dict(
            status="done",
            mood=u["mood"],
            sure=u["sure"],
            topics=json.dumps(u["topics"]),
            serious=u["serious"],
            by=u["by"],
        )
    path = D.DATA / "audio" / r["audio"]
    try:
        if r["wa"]:  # WhatsApp has no 5-second stop
            s = speech.transcribe(path, limit=whatsapp.NOTE_SECONDS)
        else:
            s = speech.transcribe(path)
    except speech.BadAudio:
        return dict(status="failed")
    shape = s.get("shape", "")
    if not s["text"]:
        return dict(status="silent", seconds=s["seconds"])
    if s["confidence"] < UNCLEAR:  # a guess at the words would become an invented mood
        return dict(
            status="unclear",
            seconds=s["seconds"],
            text=s["text"],
            confidence=s["confidence"],
            shape=shape,
            serious=understand(s["text"])["serious"] or "unclear",
        )
    u = understand(s["text"])
    return dict(
        status="done",
        seconds=s["seconds"],
        text=s["text"],
        confidence=s["confidence"],
        shape=shape,
        mood=u["mood"],
        sure=u["sure"],
        topics=json.dumps(u["topics"]),
        serious=u["serious"],
        by=u["by"],
    )


def run_pending():
    n = 0
    while True:
        with D.db() as c:
            r = c.execute(
                "select * from reviews where status='pending' and next_try<=? order by id limit 1", (time.time(),)
            ).fetchone()
        if not r:
            return n
        try:
            out = process(r)
        except Exception:
            # Our problem (model missing, no memory), not the customer's: keep the review and try again later.
            log.exception("review %s, try %s", r["id"], r["tries"] + 1)
            out = dict(tries=r["tries"] + 1, next_try=time.time() + 30 * 4 ** r["tries"])
            if out["tries"] >= TRIES:
                out["status"] = "failed"
        with D.db() as c:  # the customer may have deleted it meanwhile: then this updates nothing
            c.execute(f"update reviews set {','.join(k + '=?' for k in out)} where id=?", [*out.values(), r["id"]])
        n += 1


def purge(now=None):
    from . import whatsapp

    now = now or time.time()
    with D.db() as c:
        c.execute(
            """update reviews set phone=null, ip='', device='' where (phone is not null or ip!='' or device!='')
            and created < ? - (select keep_days from shops where id=shop_id)*86400""",
            (now,),
        )
        c.execute(
            "update asks set name='' where name!='' and created < ? - (select keep_days from shops where id=shop_id)*86400",
            (now,),
        )
        old = c.execute(
            "select r.id, r.audio from reviews r join shops s on s.id=r.shop_id where r.audio is not null and r.status!='pending' and r.created < ? - s.keep_days*86400",
            (now,),
        ).fetchall()
        for r in old:
            (D.DATA / "audio" / r["audio"]).unlink(missing_ok=True)
            c.execute("update reviews set audio=null where id=?", (r["id"],))
        c.execute("delete from sessions where expires < ?", (now,))
        whatsapp.purge(c, now)
    return len(old)


def loop(stop):
    from . import whatsapp

    last = 0
    while not stop.is_set():
        try:
            whatsapp.before_reviews()
            run_pending()
            whatsapp.after_reviews()
            alerts.send_due()
            if time.time() - last > 3600:
                purge()
                last = time.time()
        except Exception:
            log.exception("worker")
        wake.wait(5)
        wake.clear()
