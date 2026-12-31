"""Reviews and complaints over WhatsApp, against the project's stand-in for Meta's servers (tests/fake_whatsapp.py)."""

import base64
import json
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
from fake_whatsapp import FakeWhatsApp
from test_app import shop, wav

CUSTOMER, OWNER = "919811111111", "919822222222"


@pytest.fixture
def world(app, monkeypatch):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error", lifespan="off"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    with FakeWhatsApp(f"http://127.0.0.1:{port}/whatsapp", retries=(0.01,)) as fake:
        n = fake.do("number", connected=True)
        for k, v in dict(
            PHONE_ID=n["phone_number_id"],
            TOKEN=n["token"],
            APP_SECRET="fake-secret",
            VERIFY="fake-verify",
            NUMBER="919800000000",
            GRAPH=fake.url + "/v26.0",
        ).items():
            monkeypatch.setenv("WA_" + k, v)
        yield World(app, fake, n["phone_number_id"], monkeypatch)
    server.should_exit = True


class World:
    def __init__(self, app, fake, number, monkeypatch):
        self.app, self.fake, self.number, self.monkeypatch = app, fake, number, monkeypatch
        self.owner, self.spot = shop(app)
        self.seen = 0

    def work(self):
        from app import jobs, whatsapp

        for _ in range(2):  # receipts for what the first round sent arrive before the second
            self.fake.settle()
            whatsapp.before_reviews()
            jobs.run_pending()
            whatsapp.after_reviews()

    def says(self, who, heard=None, **kw):
        """Someone writes; the app does its work. `heard` is what the speech model makes of a voice note."""
        from app import main

        if heard is not None:
            main.fake = {"text": heard, "confidence": 0.9, "seconds": 2.0}
            kw["audio"] = base64.b64encode(wav()).decode()
        r = self.fake.do("say", to=self.number, sender=who, **kw)
        self.work()
        return r

    def new(self):
        """Messages sent since the last look: (to, text, buttons, id)."""
        out = []
        for m in self.fake.sent[self.seen :]:
            if m.get("type") == "text":
                out.append((m["to"], m["text"]["body"], [], m["id"]))
            elif m.get("type") == "interactive":
                b = [x["reply"] for x in m["interactive"]["action"]["buttons"]]
                out.append((m["to"], m["interactive"]["body"]["text"], b, m["id"]))
            elif m.get("type") == "template":
                out.append((m["to"], "template", [], m["id"]))
        self.seen = len(self.fake.sent)
        return out

    def connect_owner(self):
        link = self.owner.post("/api/whatsapp/link").json()["link"]
        self.says(OWNER, text=link.split("LINK-")[0][:0] + "Connect my shop: LINK-" + link.split("LINK-")[1])
        assert "Connected" in self.new()[0][1]

    def scan(self, who=CUSTOMER):
        self.says(who, text=f"Hi Ravi Salon! ({self.spot['code']})")
        return self.new()

    def board(self):
        return self.owner.get("/api/reviews").json()

    def later(self, seconds):
        now = time.time() + seconds
        self.monkeypatch.setattr(time, "time", lambda: now)


@pytest.fixture(autouse=True)
def fake_model(app, monkeypatch):
    """Unhappy if it says kharab, wait or rude; the word list still finds serious ones."""

    def f(t):
        from app import understand

        bad = any(w in t for w in ("kharab", "wait", "rude", "allergy", "der"))
        topics = {"wait": "bad"} if "wait" in t or "der" in t else {}
        why = understand.words(t)
        return {
            "mood": "unhappy" if bad else "happy",
            "sure": 0.95,
            "topics": topics,
            "serious": why,
            "by": "test",
        }

    from app import jobs

    monkeypatch.setattr(jobs, "understand", f)


def test_one_complaint_from_voice_note_to_sorted(world):
    world.connect_owner()
    r = TestClient(world.app).get(f"/w/{world.spot['code']}", follow_redirects=False)
    assert (
        r.headers["location"].startswith("https://wa.me/919800000000?text=")
        and world.spot["code"] in r.headers["location"]
    )
    ((to, hello, _, _),) = world.scan()
    assert to == CUSTOMER and "Ravi Salon" in hello and "5 seconds" in hello

    world.says(CUSTOMER, heard="bahut der lagi")
    ((to, question, _, _),) = world.new()
    assert to == CUSTOMER and "Kitni der" in question  # the question fits the complaint, in the customer's language

    world.says(CUSTOMER, heard="ek ghanta")
    sent = world.new()
    assert sent[0][0] == CUSTOMER and "bata diya" in sent[0][1]
    to, alert, _, alert_id = sent[1]
    assert to == OWNER and "bahut der lagi" in alert and "ek ghanta" in alert
    assert CUSTOMER not in alert

    world.says(OWNER, text="Sorry! Agli baar pehle aap.", reply_to=alert_id)
    sent = world.new()
    assert sent[0][0] == CUSTOMER and sent[0][1] == "*Ravi Salon*: Sorry! Agli baar pehle aap."
    assert OWNER not in sent[0][1]
    b = world.board()
    assert b["needs"] == [] and b["waiting"][0]["case"] == "replied"
    assert b["waiting"][0]["talk"][-1]["sent"] == "delivered"
    assert b["won"] == {"cases": 1, "sorted": 0, "answered": 1}

    world.work()
    assert world.new() == []  # too early to ask
    world.later(3 * 3600 + 60)
    world.work()
    ((to, ask, buttons, _),) = world.new()
    assert to == CUSTOMER and "theek kar di" in ask and len(buttons) == 2
    world.says(CUSTOMER, button=buttons[1])  # not yet
    sent = world.new()
    assert "Ab bhi kya" in sent[0][1] and "Not sorted yet" in sent[1][1]
    assert world.board()["needs"][0]["case"] == "open"

    world.says(OWNER, text="Call kar rahe hain", reply_to=sent[1][3])
    world.new()
    i = world.board()["waiting"][0]["id"]
    assert world.owner.patch(f"/api/reviews/{i}", json={"handled": True}).status_code == 409  # not the shop's to close
    assert world.owner.post(f"/api/reviews/{i}/sorted").status_code == 200
    world.work()
    ((_, _, buttons, _),) = world.new()
    world.says(CUSTOMER, button=buttons[0], times=2)
    sent = world.new()
    assert [x[0] for x in sent] == [CUSTOMER, OWNER] and "Sorted" in sent[1][1]
    b = world.board()
    assert b["won"] == {"cases": 1, "sorted": 1, "answered": 1} and b["needs"] == b["waiting"] == []


def test_repeated_webhooks_make_one_review(world):
    world.scan()
    world.says(CUSTOMER, heard="mast kaam", times=3)
    world.fake.do("again")
    world.work()
    assert len(world.board()["reviews"]) == 1
    ((_, text, buttons, _),) = world.new()
    assert "post your words" in text
    world.says(CUSTOMER, button=buttons[0])
    assert world.board()["reviews"][0]["share"]
    assert world.board()["funnel"]["opened"] == world.board()["funnel"]["sent"] == 1


def test_unsigned_or_wrongly_signed_webhooks_are_refused(world):
    c = TestClient(world.app)
    assert c.post("/whatsapp", json={"entry": []}).status_code == 403
    assert c.post("/whatsapp", json={"entry": []}, headers={"X-Hub-Signature-256": "sha256=00"}).status_code == 403
    assert world.fake.do("verify")["ok"]
    assert c.get("/whatsapp?hub.verify_token=no&hub.challenge=1").status_code == 403


def test_expired_voice_note_asks_again(world):
    world.scan()
    world.monkeypatch.setattr(world.fake, "add_media", lambda *a: dict(id="999", mime_type="audio/ogg", sha256=""))
    world.says(CUSTOMER, heard="kharab tha")
    assert "could not hear" in world.new()[0][1] and world.board()["reviews"] == []


def test_a_token_problem_loses_nothing(world):
    from app import whatsapp

    world.scan()
    good = whatsapp.env("TOKEN")
    world.monkeypatch.setenv("WA_TOKEN", "wrong")
    world.says(CUSTOMER, heard="kharab tha")
    assert world.board()["reviews"] == [] and world.new() == []
    world.monkeypatch.setenv("WA_TOKEN", good)
    world.later(60)
    world.work()
    assert world.board()["reviews"][0]["text"] == "kharab tha"
    assert "went wrong" in world.new()[0][1] or "galat hua" in world.fake.sent[-1]["text"]["body"]


def test_answer_after_24_hours_waits_and_template_reopens_the_chat(world):
    world.monkeypatch.setenv("WA_TEMPLATE", "shop_answered")
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.new()
    i = world.board()["needs"][0]["id"]
    world.later(25 * 3600)
    assert world.owner.post(f"/api/reviews/{i}/reply", json={"text": "Please come back"}).status_code == 200
    world.work()
    assert [x[1] for x in world.new()] == ["template"]
    assert world.board()["waiting"][0]["talk"][-1]["sent"] == "waiting"  # the owner can see it has not arrived
    world.fake.offset = 25 * 3600
    world.says(CUSTOMER, text="?")
    assert "*Ravi Salon*: Please come back" in [x[1] for x in world.new()]


def test_meta_says_the_24_hours_are_over(world):
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.new()
    i = world.board()["needs"][0]["id"]
    world.fake.do("clock", forward=25 * 3600)  # only Meta's clock: ours thinks the chat is open
    world.owner.post(f"/api/reviews/{i}/reply", json={"text": "Please come back"})
    world.work()
    assert world.board()["waiting"][0]["talk"][-1]["sent"] == "waiting"


def test_serious_reaches_the_shop_before_the_answer(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="facial se allergy ho gayi")
    sent = world.new()
    assert "theek hain" in sent[0][1] and sent[1][0] == OWNER and "health: allergy" in sent[1][1]
    world.says(CUSTOMER, text="chehra sooj gaya")
    sent = world.new()
    assert sent[1][0] == OWNER and "chehra sooj gaya" in sent[1][1]


def test_silence_after_the_question_still_reaches_the_shop(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="bahut wait kiya")
    assert [x[0] for x in world.new()] == [CUSTOMER]
    world.later(301)
    world.work()
    assert [x[0] for x in world.new()] == [OWNER]


def test_owner_text_without_a_swipe_goes_to_nobody(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.says(CUSTOMER, text="baal jala diye")
    world.new()
    world.says(OWNER, text="sorry ji")
    ((to, text, _, _),) = world.new()
    assert to == OWNER and "Swipe" in text


def test_a_stranger_cannot_answer_for_the_shop_or_close_a_case(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.says(CUSTOMER, text="baal jala diye")
    alert = world.new()[-1]
    i = world.board()["needs"][0]["id"]
    world.says("919833333333", text="free haircut", reply_to=alert[3])
    world.says("919833333333", button={"id": f"sorted:yes:{i}", "title": "Yes"})
    assert [x[0] for x in world.new()] == ["919833333333"]
    assert world.board()["needs"][0]["case"] == "open"
    other, _ = shop(world.app, "other@x.in")
    assert other.post(f"/api/reviews/{i}/reply", json={"text": "hi"}).status_code == 404


def test_delete_removes_everything_of_that_customer(world):
    from app import db

    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.says(CUSTOMER, heard="baal kharab")
    world.says(CUSTOMER, text="delete")
    assert world.new()[-1][1].startswith("Deleted")
    assert world.board()["reviews"] == [] and list((db.DATA / "audio").iterdir()) == []
    with db.db() as c:
        assert c.execute("select count(*) from talk").fetchone()[0] == 0
        assert all(r["body"] == "" for r in c.execute("select body from wa_in"))


def test_numbers_are_deleted_after_the_shops_own_days(world):
    from app import db, jobs

    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.later(31 * 86400)
    jobs.purge()
    with db.db() as c:
        dump = json.dumps(
            [
                list(map(str, r))
                for t in ("reviews", "chats", "wa_in", "wa_out", "visits")
                for r in c.execute(f"select * from {t}")
            ]
        )
    assert CUSTOMER not in dump and "kaam kharab tha" in dump
    i = world.board()["needs"][0]["id"]
    assert world.owner.post(f"/api/reviews/{i}/reply", json={"text": "hi"}).status_code == 409
    assert world.owner.patch(f"/api/reviews/{i}", json={"handled": True}).status_code == 200


def test_no_answer_is_never_counted_as_sorted(world):
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    i = world.board()["needs"][0]["id"]
    world.owner.post(f"/api/reviews/{i}/reply", json={"text": "Sorry"})
    world.work()
    world.later(4 * 3600)
    world.work()
    world.later(4 * 86400)
    world.work()
    b = world.board()
    assert b["needs"] == b["waiting"] == [] and b["reviews"][0]["case"] == "quiet" and b["won"]["sorted"] == 0


def test_without_whatsapp_the_code_opens_the_page(app):
    o, s = shop(app)
    r = TestClient(app).get(f"/w/{s['code']}", follow_redirects=False)
    assert r.headers["location"] == f"/r/{s['code']}"
    assert (
        o.post("/api/whatsapp/link").status_code == 409
        and TestClient(app).post("/whatsapp", json={}).status_code == 404
    )


def asked_if_sorted(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.says(CUSTOMER, text="baal jala diye")
    i = world.board()["needs"][0]["id"]
    world.owner.post(f"/api/reviews/{i}/reply", json={"text": "Sorry"})
    world.work()
    world.owner.post(f"/api/reviews/{i}/sorted")
    world.work()
    world.new()


@pytest.mark.parametrize("how", ["text", "heard"])
@pytest.mark.parametrize(
    "words",
    [
        "haan reply aaya lekin abhi bhi ganda hai",
        "yes they called but still dirty",
        "ji paisa wapas mila par aadha hi",
        "no problem, sorted now",
        "yes sorted nahi hua",
    ],
)
def test_more_than_a_yes_goes_to_the_shop_and_closes_nothing(world, words, how):
    asked_if_sorted(world)
    world.says(CUSTOMER, **{how: words})
    b = world.board()
    assert b["won"]["sorted"] == 0 and b["needs"][0]["case"] == "open"
    line = b["needs"][0]["talk"][-1]
    assert line["text"] == words and line["audio"] == (how == "heard")
    sent = world.new()
    ((_, _, buttons, _),) = [x for x in sent if x[0] == CUSTOMER]
    assert len(buttons) == 2 and any(x[0] == OWNER and words in x[1] for x in sent)
    world.says(CUSTOMER, button=buttons[0])
    assert world.board()["won"]["sorted"] == 1


@pytest.mark.parametrize(
    "words, state",
    [
        ("Haan ji.", "sorted"),
        ("yes, thank you!", "sorted"),
        ("हो गया", "sorted"),
        ("हाँ", "sorted"),
        ("हां जी", "sorted"),
        ("All good now", "sorted"),
        ("ha ho gaya", "sorted"),
        ("नहीं", "open"),
        ("abhi nahi", "open"),
        ("No", "open"),
    ],
)
def test_a_plain_yes_or_no_counts(world, words, state):
    asked_if_sorted(world)
    world.says(CUSTOMER, text=words)
    assert world.board()["reviews"][0]["case"] == state


def sounds_happy(world, why):
    from app import jobs

    world.monkeypatch.setattr(
        jobs, "understand", lambda t: {"mood": "happy", "sure": 0.8, "topics": {}, "serious": why, "by": "t"}
    )


def test_serious_but_happy_sounding_still_alerts_the_shop(world):
    sounds_happy(world, "maybe health, they said “expired dawai”")
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="expired dawai de di")
    sent = world.new()
    assert sent[0][0] == CUSTOMER and "Did anything go wrong?" in sent[0][1]
    assert sent[1][0] == OWNER and "maybe health" in sent[1][1]


def test_a_false_alarm_can_be_put_away(world):
    sounds_happy(world, "maybe health, they said “hospital”")
    world.scan()
    world.says(CUSTOMER, heard="hospital ke paas hai")
    world.says(CUSTOMER, text="nahi, sab theek")
    b = world.board()
    assert b["needs"] == [] and b["won"]["cases"] == 0
    other = "919844444444"
    world.scan(other)
    world.says(other, heard="hospital ke paas hai")
    i = world.board()["needs"][0]["id"]
    assert world.owner.patch(f"/api/reviews/{i}", json={"handled": True}).status_code == 200


@pytest.mark.skipif(not (Path(__file__).parent.parent / "models/reviews/model.onnx").exists(), reason="no model")
@pytest.mark.parametrize(
    "words", ["expired dawai de di", "expired medicine de di", "khane ke baad ulti hui poori raat"]
)
def test_the_real_model_and_list_alert_on_these(words):
    import importlib

    from app import understand

    importlib.reload(understand)
    assert understand.understand(words)["serious"]


def test_one_bad_voice_note_does_not_block_the_others(world):
    from app import speech

    other = "919844444444"
    for who in (CUSTOMER, other):
        world.scan(who)
        world.says(who, heard="kaam kharab tha")
    good = speech.transcribe

    def broken(*a, **k):
        raise MemoryError

    world.monkeypatch.setattr(speech, "transcribe", broken)
    world.says(CUSTOMER, heard="baal jala diye")
    world.says(other, text="kapda phaad diya")
    assert "kapda phaad diya" in str(world.board())
    for _ in range(7):
        world.later(40000)
        world.work()
    assert "hard to hear" in str(world.board())
    world.monkeypatch.setattr(speech, "transcribe", good)


def test_an_owner_who_sends_stop_still_gets_complaints(world):
    from app import whatsapp

    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="facial se allergy ho gayi")
    with whatsapp.D.db() as c:
        c.execute("update wa_out set status='waiting' where wa=?", (OWNER,))
    world.new()
    world.says(OWNER, text="stop")
    assert any("allergy" in x[1] for x in world.new() if x[0] == OWNER)


def test_unreachable_after_the_number_is_deleted(world):
    from app import jobs

    asked_if_sorted(world)
    world.later(31 * 86400)
    jobs.purge()
    with jobs.D.db() as c:
        r = c.execute("select case_state, handled, device, wa from reviews").fetchone()
    assert tuple(r) == ("unreachable", 1, "", None)


def test_a_late_yes_still_counts(world):
    asked_if_sorted(world)
    world.later(4 * 86400)
    world.work()
    assert world.board()["reviews"][0]["case"] == "quiet"
    i = world.board()["reviews"][0]["id"]
    world.says(CUSTOMER, button={"id": f"sorted:yes:{i}", "title": "Yes"})
    assert world.board()["won"]["sorted"] == 1


def test_reactions_are_ignored(world):
    from app import whatsapp

    world.scan()
    with whatsapp.D.db() as c:
        m = {"id": "r1", "from": CUSTOMER, "type": "reaction", "reaction": {"emoji": "👍"}}
        c.execute("insert into wa_in(id,body,created) values('r1',?,?)", (json.dumps(m), time.time()))
    world.work()
    assert world.new() == []


@pytest.mark.parametrize("code, status", [(131056, "queued"), (130429, "queued"), (131026, "failed")])
def test_limits_are_tried_again_and_real_refusals_are_not(world, code, status):
    from fake_whatsapp import GraphError

    def no(*a):
        raise GraphError("no", code)

    world.monkeypatch.setattr(world.fake, "message", no)
    world.says(CUSTOMER, text=f"Hi! ({world.spot['code']})")
    from app import db

    with db.db() as c:
        assert c.execute("select status from wa_out").fetchone()[0] == status


def test_a_new_scan_is_not_mixed_up_with_an_old_complaint(world):
    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="kaam kharab tha")
    world.says(CUSTOMER, text="baal jala diye")
    world.new()
    i = world.board()["needs"][0]["id"]
    b, b_spot = shop(world.app, "b@x.in")
    world.says(CUSTOMER, text=f"Hi! ({b_spot['code']})")
    world.owner.post(f"/api/reviews/{i}/reply", json={"text": "Sorry ji"})
    world.work()
    world.owner.post(f"/api/reviews/{i}/sorted")
    world.work()
    sent = world.new()
    said_a = next(x for x in sent if "Sorry ji" in x[1])
    world.says(CUSTOMER, heard="staff rude tha")
    assert [r["text"] for r in b.get("/api/reviews").json()["reviews"]] == ["staff rude tha"]
    assert "staff rude tha" not in str(world.board())
    assert OWNER not in [x[0] for x in world.new()]
    # Swiping shop A's message still reaches shop A, and only shop A.
    world.says(CUSTOMER, text="aaj aa jaun?", reply_to=said_a[3])
    assert "aaj aa jaun?" in str(world.board()) and "aaj aa jaun?" not in str(b.get("/api/reviews").json())


def test_the_shop_can_not_reopen_what_the_customer_closed(world):
    asked_if_sorted(world)
    world.says(CUSTOMER, text="haan")
    news = next(x for x in world.new() if x[0] == OWNER)
    world.says(OWNER, text="Thanks!", reply_to=news[3])
    ((to, text, _, _),) = world.new()
    assert to == OWNER and "did not send" in text
    assert world.board()["won"]["sorted"] == 1


def test_the_shop_answers_after_the_number_is_deleted(world):
    from app import db

    world.connect_owner()
    world.scan()
    world.says(CUSTOMER, heard="facial se allergy ho gayi")
    alert = next(x for x in world.new() if x[0] == OWNER)
    with db.db() as c:
        c.execute("update reviews set wa=null")
    world.says(OWNER, text="Sorry", reply_to=alert[3])
    assert "can't be reached" in world.new()[0][1]


def test_a_second_thought_after_a_happy_review_is_heard(world):
    world.scan()
    world.says(CUSTOMER, heard="mast kaam")
    for t in ("thanks", "ok thank you ji!", "👍", "धन्यवाद"):
        world.says(CUSTOMER, text=t)
    assert len(world.board()["reviews"]) == 1
    world.says(CUSTOMER, text="actually khane mein cockroach tha, allergy ho gayi")
    assert world.board()["needs"][0]["case"] == "open"


@pytest.mark.parametrize("quiet", [False, True])
@pytest.mark.parametrize("words", ["all good", "sorted", "nahi"])
def test_a_yes_for_a_new_shop_does_not_close_the_old_complaint(world, words, quiet):
    asked_if_sorted(world)
    if quiet:
        world.later(4 * 86400)
        world.work()
    before = world.board()["reviews"][0]["case"]
    b, spot = shop(world.app, "b@x.in")
    world.says(CUSTOMER, text=f"Hi! ({spot['code']})")
    world.new()
    world.says(CUSTOMER, text=words)
    assert world.board()["reviews"][0]["case"] == before == ("quiet" if quiet else "asked")
    assert [r["text"] for r in b.get("/api/reviews").json()["reviews"]] == [words]
    assert OWNER not in [x[0] for x in world.new()]


def test_a_swiped_yes_after_a_new_scan_closes_the_old_complaint(world):
    asked_if_sorted(world)
    question = next(m for m in reversed(world.fake.sent) if m.get("type") == "interactive")["id"]
    _, spot = shop(world.app, "b@x.in")
    world.says(CUSTOMER, text=f"Hi! ({spot['code']})")
    world.says(CUSTOMER, text="haan", reply_to=question)
    assert world.board()["won"]["sorted"] == 1


@pytest.mark.parametrize("how", ["text", "heard"])
def test_a_plain_yes_counts_after_the_buttons_come_again(world, how):
    asked_if_sorted(world)
    world.says(CUSTOMER, text="haan lekin abhi bhi ganda hai")
    world.new()
    world.says(CUSTOMER, **{how: "haan"})
    assert world.board()["won"]["sorted"] == 1
    assert not any("The customer says" in x[1] for x in world.new())


def test_a_yes_after_not_yet_closes_nothing(world):
    asked_if_sorted(world)
    world.says(CUSTOMER, text="abhi nahi")
    world.says(CUSTOMER, text="haan")
    assert world.board()["won"]["sorted"] == 0
