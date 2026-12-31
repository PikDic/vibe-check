"""Fills a demo shop: python -m app.demo   (login demo@vibecheck.local, password demo-shop). Made-up reviews, sorted by the real model."""

import json
import random
import secrets
import time

from . import db as D
from .common import day, hash_pw
from .understand import understand

SAID = """haircut ekdum mast kiya|bahut der wait karna pada|staff bahut accha hai|appointment thi phir bhi aadha ghanta baithe rahe|paisa vasool|towel ganda tha
baal acche kaate par bahut late ho gaya|loved my haircut|ek ghanta line mein laga|bhaiya ne pyaar se baat ki|jagah bahut saaf hai|theek thaak tha
price thoda zyada hai|very quick service|waiting time bahut kharab hai|colour bahut accha aaya|sab badhiya tha|had to wait for an hour|music accha tha|do ghante lag gaye|service fast thi|beard bahut acchi set ki|AC band tha|massage se aaram mila|staff phone pe laga hua tha|bacche ka haircut pyaar se kiya|seat comfortable hai""".replace(
    "\n", "|"
).split("|")
SERIOUS = {
    118: "mera purse chori ho gaya yahan",
    137: "floor geela tha main gir gayi",
    148: "facial ke baad allergy ho gayi",
}


def voice(R):
    """A made-up loudness outline: a few syllables with gaps."""
    top = [R.randint(4, 9) for _ in range(10)]
    return "".join(str(max(0, top[i // 3] - (0 if i % 3 else R.randint(2, 5)))) for i in range(28))


if __name__ == "__main__":
    D.init()
    R = random.Random(4)
    now = time.time()
    with D.db() as c:
        if c.execute("select 1 from users where login='demo@vibecheck.local'").fetchone():
            raise SystemExit("The demo shop is already there.")
        sid = c.execute("insert into shops(name,created) values('Ravi Salon (demo)',?)", (now,)).lastrowid
        c.execute("insert into users(login,pw,shop_id) values('demo@vibecheck.local',?,?)", (hash_pw("demo-shop"), sid))
        spots = [
            c.execute("insert into spots(shop_id,name,code) values(?,?,?)", (sid, n, secrets.token_hex(4))).lastrowid
            for n in ("Counter", "Chair 2")
        ]
        for i, at in enumerate(sorted(now - R.random() ** 1.2 * 13.9 * 86400 for _ in range(150))):
            d = secrets.token_hex(12)
            sp = R.choice(spots)
            go = 0 if i in SERIOUS else R.random()
            c.execute(
                "insert into visits values(?,?,?,?,?,?,?,?)",
                (d, sp, day(at), at, go < 0.72, 0.72 < go < 0.8, go < 0.68, go < 0.74),
            )
            if go >= 0.74:
                continue
            if go >= 0.68:
                c.execute(
                    "insert into reviews(token,shop_id,spot_id,device,ip,created,face,status,mood,by) values(?,?,?,?,'',?,'mixed','done','mixed','customer')",
                    (d, sid, sp, d, at),
                )
                continue
            t = SERIOUS.get(i) or R.choice(SAID)
            u = understand(t)
            c.execute(
                "insert into reviews(shape,share,token,shop_id,spot_id,device,ip,created,status,text,confidence,mood,sure,topics,serious,by,handled) values(?,?,?,?,?,?,'',?,'done',?,.8,?,?,?,?,?,?)",
                (
                    voice(R),
                    int(u["mood"] == "happy" and R.random() < 0.5),
                    d,
                    sid,
                    sp,
                    d,
                    at,
                    t,
                    u["mood"],
                    u["sure"],
                    json.dumps(u["topics"]),
                    u["serious"],
                    u["by"],
                    int(now - at > 3 * 86400),
                ),
            )
        c.execute("update reviews set phone='9800000000' where text like 'floor geela%'")
        c.execute(
            "insert into fixes(shop_id,topic,did,created) values(?,'clean','Fresh towel for every customer',?)",
            (sid, now - 5 * 86400),
        )
        for i, (n, o, a) in enumerate((("Meena", 1, 1), ("Arjun", 1, 0), ("Farhan", 1, 1), ("Lata", 0, 0))):
            c.execute(
                "insert into asks(shop_id,spot_id,name,token,created,opened,answered) values(?,?,?,?,?,?,?)",
                (sid, spots[0], n, secrets.token_urlsafe(6), now - (4 - i) * 7000, o, a),
            )
        # Unhappy customers who came by WhatsApp, at different points of being put right.
        bad = [
            r["id"]
            for r in c.execute(
                "select id from reviews where shop_id=? and mood='unhappy' and serious is null and text is not null and topics like '%wait%bad%' order by id desc limit 7",
                (sid,),
            )
        ]
        asked, said = "Sorry. Kitni der wait karna pada?", "Aadha ghanta, bina bataye."
        answer = "Sorry! Agli baar seedha aapka number lagega, aur chai hamari taraf se."
        for i, state in zip(bad, ("open", "replied", "sorted", "sorted", "asked", "sorted", "quiet")):
            at = c.execute("select created from reviews where id=?", (i,)).fetchone()[0]
            lines = [("app", asked), ("customer", said)] + [("shop", answer)] * (state != "open")
            for k, (who, text) in enumerate(lines + [("customer", "Haan, ho gaya")] * (state == "sorted")):
                c.execute(
                    "insert into talk(review_id,who,text,at,heard) values(?,?,?,?,1)", (i, who, text, at + 60 * k)
                )
            c.execute(
                "update reviews set case_state=?, wa=?, handled=?, ask_at=? where id=?",
                (state, f"demo-{i}", int(state in ("sorted", "quiet")), now + 86400, i),
            )
            c.execute(
                "insert or replace into chats(wa,lang,last_in,review_id) values(?,'hi',?,?)", (f"demo-{i}", at, i)
            )
        c.execute("update spots set question='How is the haircut?' where id=?", (spots[1],))
    print("Log in with demo@vibecheck.local and demo-shop")
