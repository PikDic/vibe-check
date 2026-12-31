"""Reviews as WhatsApp voice notes, and complaints settled in the same chat.

One WhatsApp number serves every shop: the code in the first message says which shop it is for, so a shop needs no Meta
account. Customer and shop talk through this number, so neither sees the other's phone number.

A complaint's life (reviews.case_state): open -> replied (the shop wrote back) -> asked ("Is it sorted?") -> sorted.
Only the customer's yes makes it sorted. "No" opens it again. No answer for 3 days makes it quiet, never sorted.

The webhook only stores messages. The worker thread does the rest, so a crash or a slow model loses nothing."""

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import db as D
from . import jobs, speech
from .common import KINDS, MAX_BYTES, day, owner, sha, spot_by_code

router = APIRouter()
log = logging.getLogger("vibecheck")

WINDOW = 24 * 3600 - 300  # WhatsApp allows free-form messages for 24 hours after a person last wrote
ANSWER_WAIT = 300  # an unhappy customer gets this long to answer before the shop is told
TRIES = 6
TRY_AGAIN = (1, 2, 4, 190, 80007, 130429, 131000, 131016, 131056)  # limits, outages, and a token we can renew
NOTE_SECONDS = 28
# Nothing but a yes or a no. "Haan, lekin abhi bhi ganda hai" is neither: the shop has to read it.
_TAIL = r"(\s+(ji|bhai|sir|haan?|sorted|ho gaya|sab theek|thanks?|thank you|shukriya|धन्यवाद|जी|हाँ|हां|हो गया))*"
YES = re.compile(rf"(yes|yep|ha|haan?|ji|all good( now)?|sorted|ho gaya|हाँ|हां|जी|हो गया){_TAIL}")
NO = re.compile(r"(no|nope|not yet|nahi+n?|abhi nahi+n?|नहीं|अभी नहीं)(\s+(ji|sir|bhai|yet|abhi|hua|जी|हुआ))*")
NOTHING = re.compile(
    r"^(no|nope|nothing|nahi+n?|sab (theek|thik|accha)|नहीं|कुछ नहीं)([\s,.!]+(nahi+n?|nothing|kuch|sab|bahut|theek|thik|accha|tha|hai|sir|ji|thanks?|नहीं))*[\s,.!]*$"
)
THANKS = re.compile(
    r"^((ok(ay)?|thanks?|thank you|thik hai|theek hai|accha|shukriya|dhanyavaad|bye|hi|hello|welcome|ठीक है|धन्यवाद|शुक्रिया)( (so much|ji|bhai|sir|जी))*[\s!.,]*)+$|^\W*$"
)
FORGET = re.compile(r"^(delete|stop|mita do|मिटाओ|मिटा दो)[\s!.]*$")
CODE = re.compile(r"\(([0-9a-f]{8})(?:-([\w-]{8}))?\)")
LINK = re.compile(r"\bLINK-([0-9A-F]{12})\b")
HINGLISH = re.compile(
    r"[\u0900-\u097f]|\b(hai|hain|tha|thi|the|nahi|nahin|bahut|mein|ka|ki|ko|kiya|gaya|gayi|accha|acha|kharab|se|ne|aur|raha|rahi)\b"
)

SAY = {
    "en": {
        "wait": "Sorry about that. How long did you wait?",
        "staff": "Sorry about that. What did they say or do?",
        "quality": "Sorry about that. What exactly went wrong?",
        "price": "Sorry about that. What were you charged, and what did you expect?",
        "clean": "Sorry about that. What was dirty, and where?",
        "place": "Sorry about that. What should they change?",
        "serious": "We are sorry. Are you okay now? Tell us what happened, so {shop} can act on it.",
        "": "Sorry about that. What went wrong?",
        "doubt": "Thank you. Did anything go wrong? Tell us here.",
        "passed": "Thank you. I have told {shop}. If they reply, it will come here.",
        "thanks": "Thank you! {shop} will hear this.",
        "share": "Thank you! {shop} will hear this. May they post your words online? Not your voice or your number.",
        "google": "You can also post it on Google: {url}",
        "unheard": "Sorry, I could not hear that. Please send it again, or type it.",
        "sorted": "Did {shop} sort it out?",
        "yes": "Yes, sorted",
        "no": "Not yet",
        "great": "Good to know. Thank you for telling us.",
        "still": "Okay. What is still wrong? I will tell {shop}.",
        "ok": "Yes",
        "nope": "No",
        "saved": "Done, thank you.",
    },
    "hi": {
        "wait": "Sorry. Kitni der wait karna pada?",
        "staff": "Sorry. Unhone kya kaha ya kiya?",
        "quality": "Sorry. Kya galat hua, thoda batayenge?",
        "price": "Sorry. Kitne paise liye, aur kitne hone chahiye the?",
        "clean": "Sorry. Kya ganda tha, aur kahan?",
        "place": "Sorry. Kya badalna chahiye?",
        "serious": "Humein afsos hai. Aap ab theek hain? Bataiye kya hua, taaki {shop} kuch kar sake.",
        "": "Sorry. Kya galat hua?",
        "doubt": "Shukriya. Kya kuch galat hua? Yahan bataiye.",
        "passed": "Shukriya. Maine {shop} ko bata diya. Unka jawab yahin aayega.",
        "thanks": "Shukriya! {shop} ise sunega.",
        "share": "Shukriya! {shop} ise sunega. Kya woh aapke shabd online daal sakte hain? Aapki awaaz ya number nahi.",
        "google": "Aap Google par bhi likh sakte hain: {url}",
        "unheard": "Sorry, sunai nahi diya. Phir se bhejiye, ya likh dijiye.",
        "sorted": "Kya {shop} ne baat theek kar di?",
        "yes": "Haan, ho gaya",
        "no": "Abhi nahi",
        "great": "Accha laga sunkar. Batane ke liye shukriya.",
        "still": "Theek hai. Ab bhi kya dikkat hai? Main {shop} ko bata dunga.",
        "ok": "Haan",
        "nope": "Nahi",
        "saved": "Ho gaya, shukriya.",
    },
}


def env(k):
    return os.environ.get("WA_" + k, "")


def ready():
    return all(env(k) for k in ("PHONE_ID", "TOKEN", "APP_SECRET", "VERIFY", "NUMBER"))


# --- Meta's Graph API ---------------------------------------------------------------------------------------------


class Refused(Exception):
    """WhatsApp said no and will say no again."""


def graph(path, body=None):
    url = (env("GRAPH") or "https://graph.facebook.com/v26.0").rstrip("/") + "/" + path
    head = {"Authorization": "Bearer " + env("TOKEN"), "Content-Type": "application/json"}
    return json.loads(fetch(url, head, json.dumps(body).encode() if body else None))


def fetch(url, head, body=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, head), timeout=20) as r:
            return r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        why = e.read(4000).decode(errors="replace")
        try:
            code = json.loads(why)["error"]["code"]
        except (ValueError, KeyError, TypeError):
            code = None
        if e.code in (400, 403, 404) and code not in TRY_AGAIN:
            raise Refused(why) from e
        raise


def download(media):
    """A voice note, fetched in two steps. The link in step one lives 5 minutes, so it is asked for again on every try."""
    blob = fetch(graph(media)["url"], {"Authorization": "Bearer " + env("TOKEN")})
    ext = next((e for m, e, _ in KINDS if blob.startswith(m)), "mp4" if blob[4:8] == b"ftyp" else None)
    if len(blob) > MAX_BYTES or not ext:
        raise Refused("not a short voice note")
    name = f"{secrets.token_hex(16)}.{ext}"
    (D.DATA / "audio" / name).write_bytes(blob)
    return name


# --- sending ------------------------------------------------------------------------------------------------------


def say(c, wa, text, review=None, talk=None, buttons=()):
    """Puts a message in the outbox. buttons: (id, title) pairs."""
    if buttons:
        rows = [{"type": "reply", "reply": {"id": i, "title": t[:20]}} for i, t in buttons]
        body = {
            "type": "interactive",
            "interactive": {"type": "button", "body": {"text": text[:1024]}, "action": {"buttons": rows}},
        }
    else:
        body = {"type": "text", "text": {"body": text[:4000]}}
    c.execute(
        "insert into wa_out(wa,review_id,talk_id,body,created) values(?,?,?,?,?)",
        (wa, review, talk, json.dumps(body), time.time()),
    )


def sorted_after():
    return float(env("SORTED_AFTER") or 3 * 3600)


def address(wa):
    return {"recipient": wa[2:]} if wa.startswith("u:") else {"to": wa}


def flush():
    """Sends what is queued, in order for each person. Outside the 24 hours a message waits for them to write."""
    now, stuck = time.time(), set()
    with D.db() as c:
        rows = c.execute(
            "select o.*, h.last_in, h.nudged from wa_out o left join chats h on h.wa=o.wa where o.status='queued' order by o.id"
        ).fetchall()
    for r in rows:
        if r["wa"] in stuck:
            continue
        if r["next_try"] > now:
            stuck.add(r["wa"])
            continue
        change = {}
        try:
            if now - (r["last_in"] or 0) > WINDOW:
                change["status"] = "waiting"
                nudge(r["wa"])
            else:
                a = graph(
                    env("PHONE_ID") + "/messages",
                    {"messaging_product": "whatsapp", **address(r["wa"]), **json.loads(r["body"])},
                )
                change = {"status": "sent", "wamid": a["messages"][0]["id"]}
        except Refused as e:
            log.warning("WhatsApp refused message %s: %s", r["id"], e)
            change = {"status": "failed"}
        except Exception:
            log.exception("WhatsApp message %s, try %s", r["id"], r["tries"] + 1)
            stuck.add(r["wa"])
            change = {"tries": r["tries"] + 1, "next_try": now + 30 * 4 ** r["tries"]}
            if change["tries"] >= TRIES:
                change["status"] = "failed"
        with D.db() as c:
            if change.get("status") == "sent" and r["talk_id"]:  # it may have waited: give the shop's fix some time
                c.execute(
                    "update reviews set ask_at=max(ask_at,?) where id=? and case_state='replied'",
                    (now + min(600, sorted_after()), r["review_id"]),
                )
            c.execute(f"update wa_out set {','.join(k + '=?' for k in change)} where id=?", [*change.values(), r["id"]])


def nudge(wa):
    """The one kind of message allowed after 24 hours: an approved, paid template. At most one a day for each person."""
    if not env("TEMPLATE"):
        return
    with D.db() as c:
        if not c.execute(
            "update chats set nudged=? where wa=? and nudged<?", (time.time(), wa, time.time() - 86400)
        ).rowcount:
            return
    template = {"name": env("TEMPLATE"), "language": {"code": env("TEMPLATE_LANG") or "en"}}
    try:
        graph(
            env("PHONE_ID") + "/messages",
            {"messaging_product": "whatsapp", **address(wa), "type": "template", "template": template},
        )
    except Exception:
        log.exception("WhatsApp template")  # the message itself still waits, and the dashboard shows it


# --- the webhook --------------------------------------------------------------------------------------------------


@router.get("/whatsapp")
def verify(req: Request):
    q = req.query_params
    if not ready() or not hmac.compare_digest(q.get("hub.verify_token", "").encode(), env("VERIFY").encode()):
        raise HTTPException(403, "No.")
    return PlainTextResponse(q.get("hub.challenge", ""))


@router.post("/whatsapp")
async def webhook(req: Request):
    raw = await req.body()
    if not ready():
        raise HTTPException(404, "Not found.")
    sign = "sha256=" + hmac.new(env("APP_SECRET").encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sign.encode(), req.headers.get("X-Hub-Signature-256", "").encode()):
        raise HTTPException(403, "No.")
    rows = []
    for e in json.loads(raw).get("entry", []):
        for ch in e.get("changes", []):
            v = ch.get("value", {})
            if ch.get("field") != "messages" or v.get("metadata", {}).get("phone_number_id") != env("PHONE_ID"):
                continue
            rows += [(m["id"], m) for m in v.get("messages", [])]
            rows += [(f"{s['id']}:{s['status']}", s) for s in v.get("statuses", [])]
    with D.db() as c:  # WhatsApp repeats webhooks: the message id makes the second copy a no-op
        c.executemany(
            "insert or ignore into wa_in(id,body,created) values(?,?,?)",
            [(i, json.dumps(m), time.time()) for i, m in rows],
        )
    jobs.wake.set()
    return {"ok": True}


# --- what a message means -----------------------------------------------------------------------------------------


def sender(m):
    return m.get("from") or ("u:" + m["from_user_id"] if m.get("from_user_id") else "")


def read_inbox():
    now, stuck = time.time(), set()
    with D.db() as c:
        rows = c.execute("select rowid, * from wa_in where done=0 order by rowid").fetchall()
    for r in rows:
        m = json.loads(r["body"])
        who = sender(m)
        if who and who in stuck:
            continue  # keep each person's messages in order
        if r["next_try"] > now:
            stuck.add(who)
            continue
        name, lost = None, False
        try:
            if m.get("type") == "audio":
                try:
                    name = download(m["audio"]["id"])
                except Refused as e:
                    log.warning("voice note gone: %s", e)
                    lost = True
                except Exception:
                    if r["tries"] + 1 < TRIES:
                        raise
                    lost = True
            with D.db() as c:
                if "status" in m:
                    receipt(c, m)
                elif who:
                    message(c, who, m, name, lost)
                c.execute("update wa_in set done=1, body='' where id=?", (r["id"],))
        except Exception:
            log.exception("WhatsApp message in, try %s", r["tries"] + 1)
            stuck.add(who)
            if name:
                (D.DATA / "audio" / name).unlink(missing_ok=True)
            with D.db() as c:
                c.execute(
                    "update wa_in set tries=tries+1, next_try=?, done=? where id=?",
                    (now + 30 * 4 ** r["tries"], 2 if r["tries"] + 1 >= TRIES else 0, r["id"]),
                )


def receipt(c, s):
    o = c.execute("select * from wa_out where wamid=?", (s["id"],)).fetchone()
    if not o:
        return
    if s["status"] == "failed":
        late = any(e.get("code") == 131047 for e in s.get("errors", []))
        if late:  # their 24 hours were over after all: queue it again, and it will wait
            c.execute("update chats set last_in=0 where wa=?", (o["wa"],))
        c.execute("update wa_out set status=? where id=?", ("queued" if late else "failed", o["id"]))
    elif s["status"] in ("delivered", "read"):
        c.execute("update wa_out set status='delivered' where id=? and status='sent'", (o["id"],))


def message(c, wa, m, audio, lost):
    """One message from one person. `audio` is the saved voice note, if it was one."""
    if m.get("type") in ("reaction", "system", "unsupported"):
        return None
    at = min(float(m.get("timestamp") or time.time()), time.time())
    c.execute("insert or ignore into chats(wa,last_in) values(?,0)", (wa,))
    c.execute("update chats set last_in=max(last_in,?) where wa=?", (at, wa))
    c.execute("update wa_out set status='queued' where wa=? and status='waiting'", (wa,))
    chat = c.execute("select * from chats where wa=?", (wa,)).fetchone()
    text = (m.get("text", {}).get("body") or "").strip()[:1000]
    low = text.lower()
    if m.get("type") == "button":
        return  # the template's button only opens the 24 hours; what was waiting goes out now
    if m.get("type") == "interactive":
        return pressed(c, wa, chat, m["interactive"].get("button_reply", {}).get("id", ""))
    if link := LINK.search(text):
        return connect(c, wa, link[1])
    if FORGET.match(low):
        return forget(c, wa)
    if code := CODE.search(text):
        return scanned(c, wa, code[1], code[2])
    replied_to = c.execute(
        "select r.*, s.name shop from wa_out o join reviews r on r.id=o.review_id join shops s on s.id=r.shop_id where o.wamid=? and s.owner_wa=? and coalesce(r.wa,'')!=?",
        (m.get("context", {}).get("id", ""), wa, wa),
    ).fetchone()
    mine = c.execute("select * from shops where owner_wa=?", (wa,)).fetchone()
    if replied_to:
        if replied_to["case_state"] not in ("open", "replied", "asked", "quiet"):
            drop(audio)
            return say(c, wa, "The customer said this one is sorted, so I did not send that.")
        if not replied_to["wa"]:
            drop(audio)
            return say(c, wa, "Their number has been deleted, so they can't be reached any more.")
        if not text:
            drop(audio)
            return say(c, wa, "Please type your answer. I can't pass on voice notes or pictures yet.")
        reply(c, replied_to, text)
        return say(c, wa, "Sent. I will ask them later if it is sorted.")
    if mine and (chat["stage"] == "" or chat["last_scan"] < time.time() - 1800):
        drop(audio)
        waiting = c.execute(
            "select count(*) from reviews where shop_id=? and case_state='open'", (mine["id"],)
        ).fetchone()[0]
        return say(
            c,
            wa,
            f"{waiting} waiting for your answer. Swipe a complaint to the right and type, so it goes to the right customer."
            if waiting
            else "Nobody is waiting for your answer. Complaints will come here.",
        )
    if not chat["spot_id"]:
        drop(audio)
        return say(c, wa, "Namaste! Scan the code at the shop first, then send your voice note here.")
    s = c.execute(
        "select p.id spot_id, p.shop_id, s.name shop from spots p join shops s on s.id=p.shop_id where p.id=?",
        (chat["spot_id"],),
    ).fetchone()
    t = SAY[chat["lang"]]
    if lost or not (audio or text):
        return say(c, wa, t["unheard"])
    # Which complaint is this about? The message they swiped, else a bare yes or no to "Is it sorted?", else the one the
    # chat is on. After a new scan none of them: that is a review for the new shop.
    find = "select r.id from reviews r where r.wa=? and r.case_state in ('open','replied','asked') and "
    case = c.execute(
        find + "r.id=(select review_id from wa_out where wamid=? and wa=?)",
        (wa, m.get("context", {}).get("id", ""), wa),
    ).fetchone()
    fresh = chat["stage"] in ("ask", "heard")
    if not case and not fresh and (YES.fullmatch(plain(text)) or NO.fullmatch(plain(text))):
        case = c.execute(
            "select id from reviews where wa=? and case_state in ('asked','quiet') order by ask_at desc", (wa,)
        ).fetchone()
    if not case and chat["stage"] in ("question", "case"):
        case = c.execute(find + "r.id=?", (wa, chat["review_id"])).fetchone()
    if case:
        c.execute(
            "insert into talk(review_id,who,text,audio,at) values(?,'customer',?,?,?)", (case["id"], text, audio, at)
        )
        return None  # heard() takes it from here, once the words are known
    if text and chat["stage"] == "done" and (THANKS.match(low) or YES.fullmatch(plain(text))):
        return None  # "thanks" after a review is not another review
    if c.execute("select count(*) from reviews where wa=? and created>?", (wa, time.time() - 600)).fetchone()[0] >= 5:
        drop(audio)
        return say(c, wa, "You have sent a few already. Please try again later.")
    c.execute("update reviews set handled=1 where wa=? and serious='unclear' and shop_id=?", (wa, s["shop_id"]))
    d = person(wa)
    c.execute(
        "insert into reviews(token,shop_id,spot_id,ask_id,device,ip,created,audio,text,status,wa,case_state) values(?,?,?,?,?,'',?,?,?,'pending',?,'new')",
        (secrets.token_urlsafe(18), s["shop_id"], s["spot_id"], chat["ask_id"], d, at, audio, text or None, wa),
    )
    c.execute("update visits set sent=1, started=1 where device=? and spot_id=?", (d, s["spot_id"]))
    if chat["ask_id"]:
        c.execute("update asks set answered=1 where id=?", (chat["ask_id"],))
    c.execute("update chats set stage='heard' where wa=?", (wa,))


def plain(text):
    return re.sub(r"[\s,.!।]+", " ", text.lower()).strip()


def drop(audio):
    if audio:
        (D.DATA / "audio" / audio).unlink(missing_ok=True)


def person(wa):
    """Phone numbers can be guessed from a plain hash, so this one is mixed with the app's secret."""
    return hmac.new(env("APP_SECRET").encode(), wa.encode(), hashlib.sha256).hexdigest()[:24]


def scanned(c, wa, code, k):
    s = c.execute(
        "select p.id, p.shop_id, p.question, s.name shop from spots p join shops s on s.id=p.shop_id where p.code=? and p.active=1",
        (code,),
    ).fetchone()
    if not s:
        return say(c, wa, "This code is not in use any more.")
    ask = c.execute("select id from asks where token=? and shop_id=?", (k or "", s["shop_id"])).fetchone()
    if ask:
        c.execute("update asks set opened=1 where id=?", (ask["id"],))
    now = time.time()
    c.execute(
        "insert or ignore into visits(device,spot_id,day,created) values(?,?,?,?)", (person(wa), s["id"], day(now), now)
    )
    c.execute(
        "update chats set spot_id=?, ask_id=?, stage='ask', last_scan=? where wa=?",
        (s["id"], ask["id"] if ask else None, now, wa),
    )
    page = os.environ.get("PUBLIC_URL", "").rstrip("/")
    say(
        c,
        wa,
        f"*{s['shop']}*: {s['question'] or 'Kaisa raha? How was it?'}\n\n"
        "🎤 Hold the mic and say it in 5 seconds. Hindi or English.\n\n"
        f"{s['shop']} will not see your number. Send DELETE to remove everything."
        + (f"\nStay fully anonymous: {page}/r/{code}" if page else ""),
    )


def pressed(c, wa, chat, button):
    what, _, rest = button.partition(":")
    answer, _, i = rest.partition(":")
    r = c.execute(
        "select r.*, s.name shop, s.owner_wa from reviews r join shops s on s.id=r.shop_id where r.id=? and r.wa=?",
        (int(i) if i.isdigit() else 0, wa),
    ).fetchone()
    if not r:
        return
    t = SAY[chat["lang"]]
    if what == "share":
        c.execute("update reviews set share=? where id=?", (int(answer == "yes"), r["id"]))
        say(c, wa, t["saved"])
    elif what == "sorted" and (
        r["case_state"] == "asked" or answer == "yes" and r["case_state"] in ("open", "replied", "quiet")
    ):
        settle(c, r, chat, answer == "yes")


def settle(c, r, chat, yes):
    t, now = SAY[chat["lang"]], time.time()
    c.execute(
        "insert into talk(review_id,who,text,at,heard) values(?,'customer',?,?,1)",
        (r["id"], t["yes"] if yes else t["no"], now),
    )
    if yes:
        c.execute("update reviews set case_state='sorted', sorted_at=?, handled=1 where id=?", (now, r["id"]))
        c.execute("update chats set stage='done' where wa=? and review_id=? and stage!='ask'", (r["wa"], r["id"]))
        say(c, r["wa"], t["great"])
    else:
        c.execute("update reviews set case_state='open', handled=0 where id=?", (r["id"],))
        c.execute("update chats set stage='case', review_id=? where wa=?", (r["id"], r["wa"]))
        say(c, r["wa"], t["still"].format(shop=r["shop"]))
    if r["owner_wa"]:
        news = (
            "Sorted ✅ The customer said yes." if yes else "Not sorted yet, says the customer. Swipe right to answer."
        )
        say(c, r["owner_wa"], f"{news}\n\n“{r['text'] or ''}”", review=r["id"])


def connect(c, wa, code):
    s = c.execute("select id, name from shops where link_code=? and link_until>?", (sha(code), time.time())).fetchone()
    if not s:
        return say(c, wa, "That link is too old. Make a new one on the Codes page.")
    c.execute("update shops set owner_wa='' where owner_wa=?", (wa,))
    c.execute("update shops set owner_wa=?, link_code='' where id=?", (wa, s["id"]))
    say(
        c,
        wa,
        f"Connected. Unhappy customers of {s['name']} will show up here. Swipe a complaint to the right and type to answer.",
    )


def forget(c, wa):
    """Everything this person sent goes. An owner's connection stays: it is cut on the Codes page."""
    for r in c.execute(
        "select audio from reviews where wa=? union all select t.audio from talk t join reviews r on r.id=t.review_id where r.wa=?",
        (wa, wa),
    ).fetchall():
        drop(r["audio"])
    ids = "(select id from reviews where wa=?)"
    c.execute(f"delete from talk where review_id in {ids}", (wa,))
    # Alerts about other people's complaints stay: this person may also own a shop.
    c.execute(f"delete from wa_out where wa=? and review_id is null or review_id in {ids}", (wa, wa))
    c.execute("delete from reviews where wa=?", (wa,))
    c.execute("update chats set spot_id=null, ask_id=null, review_id=null, stage='' where wa=?", (wa,))
    say(c, wa, "Deleted. Nothing was kept.")


# --- after the words are known ------------------------------------------------------------------------------------


def answer_reviews():
    """The first answer to each new review: thanks, or one question if they are unhappy."""
    with D.db() as c:
        rows = c.execute(
            "select r.*, s.name shop, s.google_url from reviews r join shops s on s.id=r.shop_id where r.case_state='new' and r.status!='pending'"
        ).fetchall()
        for r in rows:
            wa, state, stage = r["wa"], "", "done"
            lang = "hi" if HINGLISH.search((r["text"] or "").lower()) else "en"
            t = SAY[lang]
            if not wa:
                pass
            elif r["status"] != "done":
                stage = "ask"
                say(c, wa, t["unheard"])
            elif r["mood"] == "unhappy" or r["serious"]:
                bad = [k for k, v in json.loads(r["topics"]).items() if v == "bad"]
                q = t["doubt" if r["mood"] == "happy" else "serious" if r["serious"] else bad[0] if bad else ""].format(
                    shop=r["shop"]
                )
                c.execute(
                    "insert into talk(review_id,who,text,at,heard) values(?,'app',?,?,1)", (r["id"], q, time.time())
                )
                say(c, wa, q)
                state, stage = "open", "question"
            else:
                google = "\n" + t["google"].format(url=r["google_url"]) if r["google_url"] else ""
                if r["mood"] == "happy":
                    say(
                        c,
                        wa,
                        t["share"].format(shop=r["shop"]) + google,
                        buttons=[(f"share:yes:{r['id']}", t["ok"]), (f"share:no:{r['id']}", t["nope"])],
                    )
                else:
                    say(c, wa, t["thanks"].format(shop=r["shop"]) + google)
            c.execute("update reviews set case_state=? where id=?", (state, r["id"]))
            # A newer scan (stage 'ask') must not be overwritten by the answer to an older review.
            c.execute(
                "update chats set stage=?, lang=?, review_id=? where wa=? and stage='heard'", (stage, lang, r["id"], wa)
            )


def hear_talk():
    """Words for voice notes inside a complaint, then on to the shop."""
    with D.db() as c:
        rows = c.execute(
            "select t.*, r.wa, r.case_state, r.wa_alerted, r.mood, s.name shop, s.owner_wa, s.google_url from talk t join reviews r on r.id=t.review_id join shops s on s.id=r.shop_id where t.heard=0 and t.next_try<=? order by t.id",
            (time.time(),),
        ).fetchall()
    for r in rows:
        try:
            hear(r)
        except Exception:  # one bad note must not hold up everyone else
            log.exception("talk %s, try %s", r["id"], r["tries"] + 1)
            with D.db() as c:
                c.execute(
                    "update talk set tries=tries+1, next_try=? where id=?",
                    (time.time() + 30 * 4 ** r["tries"], r["id"]),
                )


def hear(r):
    text = r["text"]
    if r["audio"] and r["tries"] >= TRIES:
        text = ""
    elif r["audio"]:
        try:
            x = speech.transcribe(D.DATA / "audio" / r["audio"], limit=NOTE_SECONDS)
            text = x["text"] if x["confidence"] >= jobs.UNCLEAR else ""
        except speech.BadAudio:
            text = ""
    with D.db() as c:
        c.execute(
            "update talk set heard=1, text=? where id=?", (text or "(Voice note, hard to hear. Play it.)", r["id"])
        )
        chat = c.execute("select * from chats where wa=?", (r["wa"],)).fetchone()
        if not chat:
            return
        t, low = SAY[chat["lang"]], text.lower()
        bare = plain(text)
        # The buttons may have been shown again after "yes, but": then a plain yes answers them too.
        last = c.execute("select body from wa_out where wa=? order by id desc", (r["wa"],)).fetchone()
        shown = r["case_state"] == "open" and last and f'sorted:yes:{r["review_id"]}"' in last["body"]
        if (r["case_state"] in ("asked", "quiet") or shown) and (YES.fullmatch(bare) or NO.fullmatch(bare)):
            case = c.execute(
                "select r.*, s.name shop, s.owner_wa from reviews r join shops s on s.id=r.shop_id where r.id=?",
                (r["review_id"],),
            ).fetchone()
            c.execute("delete from talk where id=?", (r["id"],))
            drop(r["audio"])
            settle(c, case, chat, bool(YES.fullmatch(bare)))
            return
        ours = chat["stage"] == "question" and chat["review_id"] == r["review_id"]
        if ours and r["mood"] == "happy" and NOTHING.match(low):
            c.execute("update reviews set case_state='', handled=1 where id=?", (r["review_id"],))
            c.execute("update chats set stage='done' where wa=?", (r["wa"],))
            say(c, r["wa"], t["great"])
            if r["wa_alerted"] and r["owner_wa"]:
                say(
                    c,
                    r["owner_wa"],
                    "The customer says nothing went wrong. You can ignore that one.",
                    review=r["review_id"],
                )
            return
        if ours:
            google = "\n" + t["google"].format(url=r["google_url"]) if r["google_url"] else ""
            say(c, r["wa"], t["passed"].format(shop=r["shop"]) + google)
            c.execute("update chats set stage='case' where wa=?", (r["wa"],))
        elif not THANKS.match(low):
            c.execute("update reviews set case_state='open', handled=0 where id=?", (r["review_id"],))
        if r["case_state"] == "asked":  # more than a yes or a no: the shop reads it, the buttons stay in reach
            ask(c, r["wa"], r["review_id"], r["shop"], t)
        if r["wa_alerted"] and r["owner_wa"] and not THANKS.match(low):
            say(
                c,
                r["owner_wa"],
                f"The customer says: “{text or 'a voice note I could not make out'}”\nSwipe right to answer.",
                review=r["review_id"],
            )


def tell_owners():
    """A complaint reaches the shop at once if serious, else when the customer has answered or 5 minutes have passed."""
    with D.db() as c:
        rows = c.execute(
            """select r.*, s.owner_wa, p.name spot from reviews r join shops s on s.id=r.shop_id join spots p on p.id=r.spot_id
            where r.case_state='open' and r.wa_alerted=0 and s.owner_wa!='' and r.created>?
            and (r.serious is not null or r.created<? or exists(select 1 from talk t where t.review_id=r.id and t.who='customer' and t.heard=1))""",
            (time.time() - 86400, time.time() - ANSWER_WAIT),
        ).fetchall()
        for r in rows:
            head = f"🔴 Unhappy customer, {r['spot']}" + (f"\n{r['serious']}" if r["serious"] else "")
            told = [f"“{r['text']}”"]
            for t in c.execute("select * from talk where review_id=? and heard=1 order by id", (r["id"],)):
                told.append(f"We asked: {t['text']}" if t["who"] == "app" else f"They said: “{t['text']}”")
            say(
                c,
                r["owner_wa"],
                head + "\n\n" + "\n".join(told) + "\n\nSwipe right and type. They will get your answer here.",
                review=r["id"],
            )
            c.execute("update reviews set wa_alerted=1 where id=?", (r["id"],))


def turn_to(c, r):
    """The chat is about this complaint now, unless they have just scanned a code: what they say next is for that shop."""
    c.execute(
        "update chats set stage='case', review_id=? where wa=? and stage not in ('ask','heard')", (r["id"], r["wa"])
    )


def reply(c, r, text):
    """The shop's answer goes to the customer. `r` needs id, wa and shop."""
    i = c.execute(
        "insert into talk(review_id,who,text,at,heard) values(?,'shop',?,?,1)", (r["id"], text, time.time())
    ).lastrowid
    chat = c.execute("select * from chats where wa=?", (r["wa"],)).fetchone()
    # Ask later if it is sorted, but before their 24 hours run out.
    now = time.time()
    after = sorted_after()
    due = now + after
    if now - chat["last_in"] < WINDOW:
        due = max(now + min(after, 600), min(due, chat["last_in"] + WINDOW - 1800))
    c.execute("update reviews set case_state='replied', ask_at=?, handled=0 where id=?", (due, r["id"]))
    turn_to(c, r)
    say(c, r["wa"], f"*{r['shop']}*: {text}", review=r["id"], talk=i)


def ask(c, wa, i, shop, t):
    buttons = [(f"sorted:yes:{i}", t["yes"]), (f"sorted:no:{i}", t["no"])]
    say(c, wa, t["sorted"].format(shop=shop), review=i, buttons=buttons)


def ask_sorted(c, r):
    chat = c.execute("select * from chats where wa=?", (r["wa"],)).fetchone()
    t = SAY[chat["lang"]]
    c.execute("update reviews set case_state='asked', ask_at=? where id=?", (time.time(), r["id"]))
    turn_to(c, r)
    ask(c, r["wa"], r["id"], r["shop"], t)


def due_questions():
    # An answer that is still waiting to be sent can not have sorted anything yet.
    now = time.time()
    with D.db() as c:
        for r in c.execute(
            "select r.*, s.name shop from reviews r join shops s on s.id=r.shop_id where r.case_state='replied' and r.wa is not null and r.ask_at<=? and not exists(select 1 from wa_out w where w.review_id=r.id and w.wa=r.wa and w.status in ('queued','waiting'))",
            (now,),
        ).fetchall():
            ask_sorted(c, r)
        c.execute(
            "update reviews set case_state='quiet', handled=1 where case_state='asked' and ask_at<?", (now - 3 * 86400,)
        )


def run(*steps):
    """Each step on its own: a missing speech model must not stop answers from going out."""
    for step in steps if ready() else ():
        try:
            step()
        except Exception:
            log.exception("WhatsApp: %s", step.__name__)


def before_reviews():
    run(read_inbox)


def after_reviews():
    run(answer_reviews, hear_talk, tell_owners, due_questions, flush)


def purge(c, now):
    """Numbers go after the shop's own number of days, like recordings do. The words stay."""
    old = "created < ? - (select keep_days from shops where id=shop_id)*86400"
    for r in c.execute(
        f"select id, audio from talk where audio is not null and review_id in (select id from reviews where {old})",
        (now,),
    ).fetchall():
        drop(r["audio"])
        c.execute("update talk set audio=null where id=?", (r["id"],))
    c.execute(
        f"update reviews set case_state='unreachable', handled=1 where wa is not null and case_state in ('replied','asked') and {old}",
        (now,),
    )
    c.execute(
        "update visits set device='x'||hex(randomblob(12)) where device not like 'x%' and created<?",
        (now - 180 * 86400,),
    )
    c.execute(f"update reviews set wa=null where wa is not null and {old}", (now,))
    c.execute(
        "delete from wa_out where created<? and status not in ('queued','waiting') or created<?",
        (now - 7 * 86400, now - 30 * 86400),
    )
    c.execute("delete from wa_in where created<?", (now - 7 * 86400,))
    c.execute(
        "delete from chats where wa not in (select owner_wa from shops) and wa not in (select wa from reviews where wa is not null) and last_in<?",
        (now - 86400,),
    )


# --- pages and the owner's side -----------------------------------------------------------------------------------


@router.get("/w/{code}")
def open_chat(code: str, k: str = ""):
    """What the printed code opens: WhatsApp with the shop's code typed in. Without WhatsApp, the web page."""
    with D.db() as c:
        s = spot_by_code(c, code)
    extra = f"-{k}" if re.fullmatch(r"[\w-]{8}", k) else ""
    if not ready():
        return RedirectResponse(f"/r/{code}" + (f"?k={k}" if extra else ""), 302)
    text = f"Hi {s['shop']}! ({code}{extra})"
    return RedirectResponse(f"https://wa.me/{env('NUMBER')}?text={urllib.parse.quote(text)}", 302)


@router.post("/api/whatsapp/link")
def link(o=Depends(owner)):
    """The owner proves the phone is theirs by sending this code from it."""
    if not ready():
        raise HTTPException(409, "WhatsApp is not set up on this server yet.")
    code = secrets.token_hex(6).upper()
    with D.db() as c:
        c.execute("update shops set link_code=?, link_until=? where id=?", (sha(code), time.time() + 1800, o["id"]))
    text = urllib.parse.quote(f"Connect my shop: LINK-{code}")
    return {"link": f"https://wa.me/{env('NUMBER')}?text={text}"}


@router.delete("/api/whatsapp/link")
def unlink(o=Depends(owner)):
    with D.db() as c:
        c.execute("update shops set owner_wa='' where id=?", (o["id"],))
    return {"ok": True}


def case_of(c, i, o):
    r = c.execute(
        "select r.*, s.name shop from reviews r join shops s on s.id=r.shop_id where r.id=? and r.shop_id=? and r.case_state in ('open','replied','asked','quiet')",
        (i, o["id"]),
    ).fetchone()
    if not r:
        raise HTTPException(404, "Not found.")
    if not r["wa"]:
        raise HTTPException(409, "Their number has been deleted, so they can't be reached any more.")
    return r


class Reply(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/api/reviews/{i}/reply")
def reply_from_page(i: int, b: Reply, o=Depends(owner)):
    if not b.text.strip():
        raise HTTPException(422, "Please type an answer.")
    with D.db() as c:
        reply(c, case_of(c, i, o), b.text.strip())
    jobs.wake.set()
    return {"ok": True}


@router.post("/api/reviews/{i}/sorted")
def ask_from_page(i: int, o=Depends(owner)):
    """The owner can ask early, but never answer for the customer."""
    with D.db() as c:
        r = case_of(c, i, o)
        if r["case_state"] == "asked":
            raise HTTPException(409, "They have been asked already.")
        ask_sorted(c, r)
    jobs.wake.set()
    return {"ok": True}


@router.get("/api/talk/{i}/audio")
def talk_audio(i: int, o=Depends(owner)):
    from fastapi.responses import FileResponse

    with D.db() as c:
        r = c.execute(
            "select t.audio from talk t join reviews r on r.id=t.review_id where t.id=? and r.shop_id=?", (i, o["id"])
        ).fetchone()
    p = D.DATA / "audio" / r["audio"] if r and r["audio"] else None
    if not p or not p.exists():
        raise HTTPException(404, "This recording has been deleted.")
    return FileResponse(p, media_type="audio/ogg", headers={"Cache-Control": "private, no-store"})
