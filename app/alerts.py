"""Emails the owner about a serious complaint or a call-back request, so it does not wait on the dashboard."""

import logging
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from . import db as D

TZ = ZoneInfo("Asia/Kolkata")

log = logging.getLogger("vibecheck")


def ready():
    return bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_FROM"))


def deliver(to, subject, body):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = os.environ["SMTP_FROM"], to, subject
    m.set_content(body)
    port = int(os.environ.get("SMTP_PORT", "587"))
    with (smtplib.SMTP_SSL if port == 465 else smtplib.SMTP)(os.environ["SMTP_HOST"], port, timeout=15) as s:
        if port != 465 and os.environ.get("SMTP_TLS", "1") == "1":
            s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(m)


def many_unhappy(limit=3):
    """One email a day once `limit` people were unhappy, faces included. A single tapped face is not worth an email."""
    today = datetime.now(TZ)
    start = today.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    n = 0
    with D.db() as c:
        rows = c.execute(
            """select s.id, s.name, s.alert_email, count(*) k from reviews r join shops s on s.id=r.shop_id
            where r.mood='unhappy' and r.created>=? and s.alert_email!='' and s.unhappy_day!=? group by s.id having k>=?""",
            (start, today.date().isoformat(), limit),
        ).fetchall()
    for r in rows:
        try:
            deliver(
                r["alert_email"],
                f"{' '.join(r['name'].split())}: {r['k']} unhappy customers today",
                "\n".join([f"{r['k']} customers were unhappy today.", os.environ.get("PUBLIC_URL", "")]),
            )
            n += 1
        except Exception:
            log.exception("daily alert for shop %s", r["id"])
            continue
        with D.db() as c:
            c.execute("update shops set unhappy_day=? where id=?", (today.date().isoformat(), r["id"]))
    return n


def send_due():
    """Tries each alert up to 3 times. alerted: 0 not sent, 1 to 2 failed tries, 9 sent."""
    if not ready():
        return 0
    with D.db() as c:
        rows = c.execute("""select r.*, s.name shop, s.alert_email, p.name spot from reviews r join shops s on s.id=r.shop_id join spots p on p.id=r.spot_id
            where r.status!='pending' and r.handled=0 and r.alerted<3 and s.alert_email!='' and (r.serious is not null and r.serious!='unclear' or r.phone is not null or r.case_state='open' and s.owner_wa='')
            and r.created > unixepoch()-86400""").fetchall()
    n = many_unhappy()
    for r in rows:
        why = (
            "wants a call back"
            if r["phone"]
            else "may have made a serious complaint"
            if r["serious"]
            else "is unhappy and waiting for an answer"
        )
        body = [
            f"A customer at {r['spot']} {why}." + (f" ({r['serious']})" if r["serious"] else ""),
            "",
            f"They said: {r['text']}" if r["text"] else "They left no words.",
        ]
        if r["phone"]:
            body += ["", f"Call: {r['phone']}"]
        if os.environ.get("PUBLIC_URL"):
            body += ["", f"Listen to it: {os.environ['PUBLIC_URL']}"]
        shop = " ".join(r["shop"].split())
        try:
            deliver(r["alert_email"], f"{shop}: a customer {why}", "\n".join(body))
            v = 9
            n += 1
        except Exception:
            log.exception("alert for review %s", r["id"])
            v = r["alerted"] + 1
        with D.db() as c:
            c.execute("update reviews set alerted=? where id=?", (v, r["id"]))
    return n
