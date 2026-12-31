import io
import math
import struct
import time
import wave

import pytest
from fastapi.testclient import TestClient


def wav(sec=1.0, amp=8000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(amp * math.sin(i / 8))) for i in range(int(16000 * sec))))
    return b.getvalue()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBE_WORKER", "0")
    from app import common, db, main, speech, understand

    monkeypatch.setattr(db, "DATA", tmp_path)
    common._tries.clear()
    main.fake = {"text": "staff bahut rude tha", "confidence": 0.9, "seconds": 2.0}
    monkeypatch.setattr(speech, "transcribe", lambda p, limit=6: main.fake)
    from app import jobs

    monkeypatch.setattr(
        jobs,
        "understand",
        lambda t: (
            {
                "mood": "unhappy",
                "sure": 0.9,
                "topics": {"staff": "bad"},
                "serious": understand.words(t, "unhappy"),
                "by": "test",
            }
            if understand._load()
            else understand.understand(t)
        ),
    )
    monkeypatch.setattr(understand, "_load", lambda: True)
    with TestClient(main.app):
        yield main.app


def shop(app, login="ravi@x.in"):
    c = TestClient(app)
    assert (
        c.post("/api/signup", json={"shop": "Ravi Salon", "login": login, "password": "longenough"}).status_code == 200
    )
    return c, c.get("/api/me").json()["spots"][0]


def speak(c, code, data=None):
    return c.post(f"/api/r/{code}", files={"audio": ("a", data or wav())})


def test_scan_to_dashboard(app):
    from app import jobs

    o, s = shop(app)
    cust = TestClient(app)
    assert cust.get(f"/api/r/{s['code']}").json()["shop"] == "Ravi Salon"
    assert speak(cust, s["code"]).status_code == 200
    assert o.get("/api/reviews").json()["reviews"][0]["status"] == "pending"
    assert jobs.run_pending() == 1
    d = o.get("/api/reviews").json()
    r = d["reviews"][0]
    assert (
        r["mood"] == "unhappy"
        and r["topics"].get("staff") == "bad"
        and (d["funnel"]["opened"], d["funnel"]["sent"]) == (1, 1)
    )
    assert o.get(f"/api/reviews/{r['id']}/audio").content[:4] == b"RIFF"


def test_shops_are_separate(app):
    from app import jobs

    a, s = shop(app)
    b, _ = shop(app, "other@x.in")
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    i = a.get("/api/reviews").json()["reviews"][0]["id"]
    assert b.get("/api/reviews").json()["count"] == 0
    assert b.get(f"/api/reviews/{i}/audio").status_code == 404
    assert b.patch(f"/api/reviews/{i}", json={"handled": True}).status_code == 404
    assert b.delete(f"/api/spots/{s['id']}").status_code == 404
    assert TestClient(app).get("/api/reviews").status_code == 401


def test_customer_can_delete(app):
    from app import db, jobs

    o, s = shop(app)
    c = TestClient(app)
    t = speak(c, s["code"]).json()["token"]
    assert c.delete(f"/api/sent/{t}").status_code == 200 and not list((db.DATA / "audio").iterdir())
    assert jobs.run_pending() == 0 and o.get("/api/reviews").json()["reviews"] == []


def test_deleted_while_processing(app, monkeypatch):
    from app import jobs, speech

    o, s = shop(app)
    c = TestClient(app)
    t = speak(c, s["code"]).json()["token"]

    def slow(p):
        c.delete(f"/api/sent/{t}")
        return {"text": "x", "confidence": 1, "seconds": 1}

    monkeypatch.setattr(speech, "transcribe", slow)
    jobs.run_pending()
    assert o.get("/api/reviews").json()["reviews"] == []


def test_bad_uploads(app):
    _, s = shop(app)
    c = TestClient(app)
    assert speak(c, s["code"], b"<html>hi</html>").status_code == 415
    assert speak(c, s["code"], b"RIFF" + b"0" * 1_600_000).status_code == 413
    assert c.post(f"/api/r/{s['code']}", data={"face": "angry"}).status_code == 422
    assert c.post(f"/api/r/{s['code']}").status_code == 422
    assert c.get("/api/r/nope").status_code == 404


def test_limits_per_phone_not_per_wifi(app):
    _, s = shop(app)
    a, b = TestClient(app), TestClient(app)
    a.get(f"/api/r/{s['code']}")
    b.get(f"/api/r/{s['code']}")
    assert [speak(a, s["code"]).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert speak(b, s["code"]).status_code == 200


def test_old_recordings_go_words_stay(app):
    from app import db, jobs

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    assert jobs.purge(time.time() + 29 * 86400) == 0 and jobs.purge(time.time() + 31 * 86400) == 1
    assert not list((db.DATA / "audio").iterdir())


def test_silence_face_phone_and_correction(app):
    from app import jobs, main

    o, s = shop(app)
    c = TestClient(app)
    main.fake = {"text": "", "confidence": 0, "seconds": 5}
    speak(c, s["code"])
    jobs.run_pending()
    t = c.post(f"/api/r/{s['code']}", data={"face": "happy"}).json()["token"]
    assert c.post(f"/api/sent/{t}/phone", json={"phone": "abc"}).status_code == 422
    assert c.post(f"/api/sent/{t}/phone", json={"phone": "98765 43210"}).status_code == 200
    face, silent = o.get("/api/reviews").json()["reviews"]
    assert silent["status"] == "silent" and silent["mood"] is None and face["phone"] == "9876543210"
    assert o.patch(f"/api/reviews/{face['id']}", json={"mood": "mixed", "topics": {"wait": "bad"}}).status_code == 200
    assert o.patch(f"/api/reviews/{face['id']}", json={"topics": {"x": "bad"}}).status_code == 422
    r = o.get("/api/reviews").json()["reviews"][0]
    assert r["mood"] == "mixed" and r["topics"] == {"wait": "bad"} and r["corrected"]


def test_google_link_is_checked_and_shown_to_all(app):
    o, s = shop(app)
    put = lambda u: o.put("/api/settings", json={"shop": "R", "google_url": u, "keep_days": 30}).status_code
    assert (
        put("javascript:alert(1)") == 422
        and put("https://evil.com/google.com/") == 422
        and put("https://google.com.evil.com/") == 422
    )
    assert put("https://g.page/r/abc/review") == 200 and TestClient(app).get(f"/api/r/{s['code']}").json()["google_url"]


def test_csv_does_not_run_formulas(app):
    from app import jobs, main

    o, s = shop(app)
    main.fake = {"text": "=HYPERLINK(1)", "confidence": 1, "seconds": 1}
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    assert "'=HYPERLINK" in o.get("/api/export.csv").text


def test_login(app):
    shop(app)
    c = TestClient(app)
    assert c.post("/api/login", json={"login": "ravi@x.in", "password": "wrong"}).status_code == 401
    assert (
        c.post("/api/login", json={"login": "RAVI@x.in ", "password": "longenough"}).status_code == 200
        and c.get("/api/me").status_code == 200
    )
    c.post("/api/logout")
    assert c.get("/api/me").status_code == 401


def test_serious_words():
    from app.understand import words

    for t in (
        "facial ke baad rashes aa gaye",
        "I want a refund",
        "staff ne mujhe thappad maara",
        "खाने के बाद उल्टी हो गई",
        "गलत तरीके से छुआ",
        "mujhe allergy ho gayi cream se",
        "staff ne badtameezi ki",
        "mera phone chori ho gaya",
        "जल गया मेरा हाथ",
        "Mera haath jal gaya.",
        "pet kharaab ho gaya",
        "cockroach dikha",
        "manager ko bulao",
    ):
        assert words(t), t
    assert (
        words("yaar mujhe allergy ho gayi") == "health: allergy" and words("खाने के बाद उल्टी हो गई") == "health: उल्टी हो"
    )
    for t in (
        "food poisoning ho gayi",
        "blood nikla",
        "bleeding",
        "electric shock laga",
        "she fainted",
        "accident ho gaya",
        "glass ka tukda khane mein",
        "lizard in the food",
        "paise wapas karo",
        "पैसे वापस करो",
        "usne mujhe galat jagah chhua",
        "there was a rat in the kitchen",
        "rat dikha",
        "refund nahi diya",
        "khoon nikla",
        "infection ho gaya",
        "hospital jana pada",
        "vomiting all night",
        "behosh ho gaya",
        "maar peet ki",
        "dhamki di",
        "gaali di",
        "harassment",
        "chori",
        "stolen",
        "fraud",
        "cheated",
        "dhokha",
        "scam",
        "police",
        "chooha tha",
        "keede the",
        "insects",
        "food me kida",
        "complaint karni hai",
        "burnt my hand",
        "galat dawai de di doctor ne",
        "floor geela tha main gir gayi",
        "glass ka tukda nikla khane mein",
        "needle was not clean",
        "he kept staring and made me uncomfortable",
        "i slipped on the stairs",
        "फिसल गया मैं",
        "expired medicine diya",
        "there was plastic in my food",
        "sui gandi thi",
        "ladki ko chheda",
        "chhed khani ki",
    ):
        assert words(t), t
    assert words("mera purse chori ho gaya yahan", "happy")
    for t in (
        "raat ko khana bahut accha tha",
        "raat ke 10 baje tak khula tha",
        "रात को खाना अच्छा था",
        "rat ko khana accha tha",
        "fruit punch was tasty",
        "never got sick here, always clean",
        "allergy friendly menu loved it",
        "koi allergy nahi hui",
        "cockroach nahi tha",
        "nacho cheddar was great",
        "anti rash cream",
        "colour purana tha",
        "girlfriend ko pasand aaya",
        "comfortable seats",
        "maine blade se shave karwaya accha tha",
    ):
        assert not words(t) and not words(t, "happy"), t
    for t in (
        "ulti side pe parking hai",
        "result accha tha, multi cuisine",
        "manager was very nice",
        "koi shikayat nahi",
        "no complaints",
        "khana accha tha",
        "rate theek hai",
        "corner table",
        "chorizo pizza",
    ):
        assert not words(t), t


def test_serious_words_with_a_no_in_them():
    from app.understand import words

    for t in (  # the "no" is about stopping it, not about whether it happened
        "khoon nahi ruk raha tha",
        "blood nahi ruk raha",
        "खून नहीं रुक रहा था",
        "ulti nahi ruk rahi thi",
        "cockroach nahi hataya",
        "rats nahi pakde abhi tak",
        "kida nahi nikala khane se",
        "without gloves blood everywhere",
        "no hygiene cockroach everywhere",
        "koi kida tha khane mein",
        "no refund given",
        "never got my refund",
        "gas leak ho raha tha",
        "गैस लीक हो रहा था",
        "aag lag gayi",
        "आग लग गई",
        "fire in the kitchen",
        "dog bit me",
        "kutte ne kaat liya",
        "they overcharged me and shouted",
    ):
        assert words(t), t
    for t in (
        "allergy nahi hui",
        "एलर्जी नहीं हुई",
        "blood nahi nikla",
        "cockroach nahi dikha",
        "khoon nahi aaya",
        "koi kida nahi",
        "koi fraud nahi hua",
        "infection nahi hua kabhi",
        "never had food poisoning here",
        "no skin allergy at all",
        "without any infection",
        "fireplace was cosy",
        "aag jaisa mast khana",
        "gas station ke paas hai",
        "hot dog bite size",
        "is sirf accha tha",
    ):
        assert not words(t) and not words(t, "happy"), t


def test_model_and_word_list_together():
    from app.understand import serious

    np = pytest.importorskip("numpy")
    kinds = lambda k, p: np.array([1 - p] + [p if i == k else 0 for i in range(6)])
    assert serious("lights went funny", "unhappy", kinds(1, 0.9)) == "maybe danger"  # no word for it: the model decides
    assert serious("lights went funny", "happy", kinds(1, 0.9)) == "maybe danger"
    assert (
        serious("mujhe allergy ho gayi", "unhappy", kinds(0, 0.9)) == "health: allergy"
    )  # exact words when we have them
    assert serious("mujhe allergy ho gayi", "unhappy", kinds(0, 0.01)) == "health: allergy"  # the model missed it
    assert serious("mujhe allergy ho gayi", "happy", kinds(0, 0.2)) == "maybe health, they said “allergy”"
    assert serious("mujhe allergy ho gayi", "happy", kinds(0, 0.9)) == "health: allergy"
    assert serious("price gir gaya", "happy", kinds(0, 0.01)) is None
    for t in (
        "cockroach nahi hataya",
        "कॉकरोच नहीं हटाया",
        "khoon nahi ruk raha tha",
    ):  # the model alone calls these happy
        assert serious(t, "happy", kinds(0, 0.01)).split(":")[0] in ("pests", "health"), t
    assert serious("allergy nahi hui", "happy", kinds(0, 0.01)) is None
    assert serious("chai thandi thi", "unhappy", kinds(0, 0.2)) is None


def test_decode_real_formats(tmp_path):
    import subprocess

    from app import speech

    (tmp_path / "a.wav").write_bytes(wav(8))
    for ext, codec in (("webm", "libopus"), ("mp4", "aac"), ("ogg", "libopus")):  # Android, iPhone, Firefox
        f = tmp_path / f"a.{ext}"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", tmp_path / "a.wav", "-ar", "48000", "-c:a", codec, f], check=True
        )
        x = speech.decode(f)
        assert len(x) == 6 * 16000 and abs(x).max() > 0.1
    (tmp_path / "b.webm").write_bytes(b"\x1aE\xdf\xa3junk")
    with pytest.raises(speech.BadAudio):
        speech.decode(tmp_path / "b.webm")


def test_unclear_words_get_no_mood(app):
    from app import jobs, main

    o, s = shop(app)
    main.fake = {"text": "maa jan dekho", "confidence": 0.2, "seconds": 5}
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    r = o.get("/api/reviews").json()["reviews"][0]
    assert r["status"] == "unclear" and r["mood"] is None
    main.fake = {"text": "mujhe allergy ho gayi cream se", "confidence": 0.3, "seconds": 5}
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    n = o.get("/api/reviews").json()["needs"]
    assert [x["serious"].split(":")[0] for x in n] == ["health", "unclear"]


def test_funnel(app):
    o, s = shop(app)
    u = f"/api/r/{s['code']}"
    a, b, c = TestClient(app), TestClient(app), TestClient(app)
    for x in (a, b, c):
        x.get(u)
        x.get(u)
    a.post(u + "/step", json={"step": "started"})
    a.post(u + "/step", json={"step": "recorded"})
    speak(a, s["code"])
    b.post(u + "/step", json={"step": "refused"})
    assert a.post(u + "/step", json={"step": "sent=1--"}).status_code == 422
    assert o.get("/api/reviews").json()["funnel"] == {
        "opened": 3,
        "started": 1,
        "refused": 1,
        "recorded": 1,
        "sent": 1,
        "voice": 1,
        "dropped": 0,
    }


def test_no_model_means_no_mood(app, monkeypatch):
    from app import jobs, understand

    monkeypatch.setattr(understand, "_load", lambda: None)
    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    r = o.get("/api/reviews").json()["reviews"][0]
    assert r["status"] == "done" and r["mood"] is None and r["text"]


def test_three_unhappy_in_a_day_sends_one_email(app, monkeypatch):
    from app import alerts

    o, s = shop(app)
    o.put("/api/settings", json={"shop": "R", "alert_email": "o@x.in"})
    sent = []
    monkeypatch.setenv("SMTP_HOST", "x")
    monkeypatch.setenv("SMTP_FROM", "a@x.in")
    monkeypatch.setattr(alerts, "deliver", lambda *a: sent.append(a[1]))
    for _ in range(5):
        TestClient(app).post(f"/api/r/{s['code']}", data={"face": "unhappy"})
        alerts.send_due()
    assert sent == ["R: 3 unhappy customers today"]


def test_alert_email(app, monkeypatch):
    from app import alerts, jobs, main

    o, s = shop(app)
    o.put("/api/settings", json={"shop": "R", "alert_email": "o@x.in"})
    sent = []
    monkeypatch.setenv("SMTP_HOST", "x")
    monkeypatch.setenv("SMTP_FROM", "a@x.in")
    monkeypatch.setattr(alerts, "deliver", lambda *a: sent.append(a))
    main.fake = {"text": "khane mein cockroach tha bahut bekaar", "confidence": 0.9, "seconds": 3}
    t = speak(TestClient(app), s["code"]).json()["token"]
    jobs.run_pending()
    assert (alerts.send_due(), alerts.send_due()) == (1, 0) and "cockroach" in sent[0][2]
    TestClient(app).post(f"/api/sent/{t}/phone", json={"phone": "9876543210"})
    assert alerts.send_due() == 1 and "9876543210" in sent[1][2]

    def down(*a):
        raise OSError

    monkeypatch.setattr(alerts, "deliver", down)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    assert [alerts.send_due() for _ in range(4)] == [0] * 4


def test_temporary_failure_is_retried(app, monkeypatch):
    from app import db, jobs, speech

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    good = speech.transcribe

    def broken(p):
        raise MemoryError

    monkeypatch.setattr(speech, "transcribe", broken)
    jobs.run_pending()
    assert (
        o.get("/api/reviews").json()["reviews"][0]["status"] == "pending" and jobs.run_pending() == 0
    )  # waits before the next try
    with db.db() as c:
        c.execute("update reviews set next_try=0")
    monkeypatch.setattr(speech, "transcribe", good)
    jobs.run_pending()
    assert o.get("/api/reviews").json()["reviews"][0]["status"] == "done"
    speak(TestClient(app), s["code"])
    monkeypatch.setattr(speech, "transcribe", broken)
    for _ in range(jobs.TRIES):
        with db.db() as c:
            c.execute("update reviews set next_try=0")
        jobs.run_pending()
    assert o.get("/api/reviews").json()["reviews"][0]["status"] == "failed"


def test_unhandled_requests_ignore_the_filters(app):
    from app import db

    o, s = shop(app)
    t = TestClient(app).post(f"/api/r/{s['code']}", data={"face": "unhappy"}).json()["token"]
    TestClient(app).post(f"/api/sent/{t}/phone", json={"phone": "9876543210"})
    with db.db() as c:
        c.execute("update reviews set created=created-15*86400")
    d = o.get("/api/reviews?days=1&spot=999").json()
    assert d["reviews"] == [] and len(d["needs"]) == 1
    o.patch(f"/api/reviews/{d['needs'][0]['id']}", json={"handled": True})
    assert o.get("/api/reviews").json()["needs"] == []


def test_same_number_again_does_not_alert_again(app):
    from app import db

    _, s = shop(app)
    c = TestClient(app)
    t = c.post(f"/api/r/{s['code']}", data={"face": "happy"}).json()["token"]
    u = f"/api/sent/{t}/phone"
    c.post(u, json={"phone": "9876543210"})
    with db.db() as x:
        x.execute("update reviews set alerted=9")
    assert c.post(u, json={"phone": "98765 43210"}).status_code == 200
    with db.db() as x:
        assert x.execute("select alerted from reviews").fetchone()[0] == 9
    assert [c.post(u, json={"phone": f"987654321{i}"}).status_code for i in (1, 2, 3)] == [200, 200, 429]


def test_numbers_are_deleted_too(app):
    from app import db, jobs

    _, s = shop(app)
    c = TestClient(app)
    t = c.post(f"/api/r/{s['code']}", data={"face": "happy"}).json()["token"]
    c.post(f"/api/sent/{t}/phone", json={"phone": "9876543210"})
    jobs.purge(time.time() + 31 * 86400)
    with db.db() as x:
        assert tuple(x.execute("select phone, ip, device from reviews").fetchone()) == (None, "", "")


def test_busy_shop_does_not_block_another(app):

    _, a = shop(app)
    _, b = shop(app, "b@x.in")
    for _ in range(40):
        TestClient(app).post(f"/api/r/{a['code']}", data={"face": "happy"})
    assert TestClient(app).post(f"/api/r/{a['code']}", data={"face": "happy"}).status_code == 429
    assert TestClient(app).post(f"/api/r/{b['code']}", data={"face": "happy"}).status_code == 200


def test_trained_model_loads_with_pinned_versions():
    from app import understand as U

    if not (U.DIR / "model.onnx").exists():
        pytest.skip("model files are not in git")
    r = U.understand("staff bahut rude tha")
    assert r["by"] == "model" and r["mood"] == "unhappy" and r["topics"].get("staff") == "bad"


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    import sqlite3

    from app import db

    monkeypatch.setattr(db, "DATA", tmp_path)
    old = db.SCHEMA
    for x in (
        "unhappy_day text not null default '',",
        "tries int not null default 0,",
        "phone_changes int not null default 0,",
    ):
        assert x in old
        old = old.replace(x, "")
    c = sqlite3.connect(tmp_path / "vibecheck.db")
    c.executescript(old)
    c.execute("insert into shops(name,created) values('R',1)")
    c.commit()
    c.close()
    db.init()
    db.init()
    with db.db() as c:
        assert (
            c.execute("select unhappy_day from shops").fetchone()[0] == ""
            and c.execute("select tries, phone_changes from reviews").fetchall() == []
        )


def test_sure_unhappy_reviews_get_a_listen_list(app, monkeypatch):
    from app import jobs

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    d = o.get("/api/reviews").json()
    assert d["needs"] == [] and len(d["listen"]) == 1
    o.patch(f"/api/reviews/{d['listen'][0]['id']}", json={"handled": True})
    assert o.get("/api/reviews").json()["listen"] == []


def test_happy_but_serious_stays_out_of_the_score_until_checked(app, monkeypatch):
    from app import jobs

    said = {
        "mood": "happy",
        "sure": 0.7,
        "topics": {"quality": "good"},
        "serious": "health: ulti ho gayi",
        "by": "model",
    }
    monkeypatch.setattr(jobs, "understand", lambda t: said)
    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    d = o.get("/api/reviews").json()
    assert (d["count"], d["held"], d["mood"]["happy"], d["topics"]["quality"]["good"]) == (0, 1, 0, 0)
    assert d["codes"] == {} and not any(x["happy"] for x in d["daily"]) and len(d["needs"]) == 1
    o.patch(f"/api/reviews/{d['needs'][0]['id']}", json={"mood": "unhappy"})
    d = o.get("/api/reviews").json()
    assert (d["count"], d["held"], d["mood"]["unhappy"]) == (1, 0, 1)


def test_expired_things():
    from app.understand import words

    for t in (
        "expired milk de diya",
        "एक्सपायर्ड दूध दे दिया",
        "एक्सपायरी डेट निकल चुकी थी",
        "the biscuits were past the expiry date",
        "expiry date nikal chuki thi",
        "expired saman wapas nahi liya",
        "mere paas expired milk aaya",
        "मेरे पास एक्सपायर्ड दूध आया",
        "ghar ke paas wali dukaan ne expired milk de diya",
        "card se pay kiya, expired milk de diya",
        "token leke wait kiya aur expired paneer diya",
        "expired medicine di, card se pay kiya",
    ):
        assert words(t, "happy"), t
    for t in (
        "nothing expired here, always fresh",
        "kabhi expired saman nahi mila",
        "expiry date check karke dete hain",
        "my coupon had expired",
        "membership expire ho gayi thi",
        "warranty expired",
        "they said it was an expired card",
        "found it by accident",
    ):
        assert not words(t, "happy"), t


def test_personal_link_counts_who_answered(app):
    o, s = shop(app)
    b, _ = shop(app, "b@x.in")
    link = o.post("/api/asks", json={"name": "Meena", "spot": s["id"]}).json()["link"]
    k = link.split("k=")[1]
    c = TestClient(app)
    assert (
        b.post("/api/asks", json={"name": "M", "spot": s["id"]}).status_code == 404
        and b.get("/api/asks").json()["asks"] == []
    )
    c.get(f"/api/r/{s['code']}?k={k}")
    assert o.get("/api/asks").json()["month"] == {"sent": 1, "opened": 1, "answered": 0}
    c.post(f"/api/r/{s['code']}", data={"face": "happy", "k": k})
    assert o.get("/api/asks").json()["asks"][0]["answered"]
    assert c.post(f"/api/r/{s['code']}", data={"face": "happy", "k": "nope"}).status_code == 200


def test_names_are_deleted_on_schedule(app):
    from app import jobs

    o, s = shop(app)
    o.post("/api/asks", json={"name": "Meena", "spot": s["id"]})
    jobs.purge(time.time() + 31 * 86400)
    assert o.get("/api/asks").json()["asks"][0]["name"] == "Name deleted"


def test_fixes_show_to_customers(app):
    o, s = shop(app)
    b, _ = shop(app, "b@x.in")
    assert o.post("/api/fixes", json={"topic": "wait", "did": "Added a second barber on Sundays"}).status_code == 200
    assert o.post("/api/fixes", json={"topic": "x", "did": "abc"}).status_code == 422
    assert TestClient(app).get(f"/api/r/{s['code']}").json()["fixes"] == [
        {"topic": "wait", "did": "Added a second barber on Sundays"}
    ]
    i = o.get("/api/fixes").json()[0]["id"]
    assert b.delete(f"/api/fixes/{i}").status_code == 404 and o.delete(f"/api/fixes/{i}").status_code == 200


def test_praise_needs_a_yes_and_a_happy_mood(app, monkeypatch):
    from app import jobs

    o, s = shop(app)
    happy = {"mood": "happy", "sure": 0.9, "topics": {}, "serious": None, "by": "t"}
    monkeypatch.setattr(jobs, "understand", lambda t: happy)
    c = TestClient(app)
    t = speak(c, s["code"]).json()["token"]
    jobs.run_pending()
    assert o.get("/api/praise").json() == []
    c.post(f"/api/sent/{t}/share", json={"share": True})
    assert len(o.get("/api/praise").json()) == 1
    c.post(f"/api/sent/{t}/share", json={"share": False})
    assert o.get("/api/praise").json() == []
    c.post(f"/api/sent/{t}/share", json={"share": True})
    c.delete(f"/api/sent/{t}")
    assert o.get("/api/praise").json() == []
    t = speak(c, s["code"]).json()["token"]
    monkeypatch.setattr(jobs, "understand", lambda t: {**happy, "mood": "unhappy"})
    jobs.run_pending()
    c.post(f"/api/sent/{t}/share", json={"share": True})
    assert o.get("/api/praise").json() == []


def test_own_question_per_code(app):
    o, s = shop(app)
    b, _ = shop(app, "b@x.in")
    u = f"/api/spots/{s['id']}"
    q = {"name": "Chair 1", "question": "How is the haircut?"}
    assert b.put(u, json=q).status_code == 404 and o.put(u, json=q).status_code == 200
    assert TestClient(app).get(f"/api/r/{s['code']}").json()["question"] == "How is the haircut?"


def test_against_the_period_before(app):
    from app import db, jobs

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    with db.db() as c:
        c.execute("update reviews set created=created-7*86400")
    d = o.get("/api/reviews?days=7").json()
    assert d["count"] == 0 and d["before"]["count"] == 1 and d["before"]["bad"]["staff"] == 1


def test_outline():
    import numpy as np

    from app.speech import outline

    assert outline(np.zeros(16000)) == "0" * 28 and outline(np.linspace(0, 1, 16000))[-1] == "9"


def test_poster_preview_is_not_a_scan(app):
    o, s = shop(app)
    TestClient(app).get(f"/api/r/{s['code']}?preview=1")
    assert o.get("/api/reviews").json()["funnel"]["opened"] == 0


def test_fix_shows_before_and_since(app):
    from app import db, jobs

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    with db.db() as c:
        c.execute("update reviews set created=created-3600")
    o.post("/api/fixes", json={"topic": "staff", "did": "New training"})
    TestClient(app).post(f"/api/r/{s['code']}", data={"face": "happy"})
    f = o.get("/api/fixes").json()[0]
    assert f["before"] == {"n": 1, "bad": 1} and f["since"] == {"n": 1, "bad": 0}


def test_note_on_a_handled_review(app):
    from app import jobs

    o, s = shop(app)
    speak(TestClient(app), s["code"])
    jobs.run_pending()
    i = o.get("/api/reviews").json()["reviews"][0]["id"]
    o.patch(f"/api/reviews/{i}", json={"handled": True, "note": "Said sorry"})
    r = o.get("/api/reviews").json()["reviews"][0]
    assert r["handled"] and r["note"] == "Said sorry"


def test_romanize():
    from app.translit import romanize

    assert romanize("खाना बहुत अच्छा था।") == "khana bahut accha tha."
    assert romanize("समझाया नहीं", True) == "samajhaaya nahin"
    assert romanize("5 star, ८ बजे") == "5 star, 8 baje"


def test_demo_shop(app, monkeypatch):
    import runpy

    from app import understand

    def fake(t):
        why = understand.words(t)
        return {"mood": "unhappy" if why else "happy", "sure": 0.9, "topics": {}, "serious": why, "by": "t"}

    monkeypatch.setattr(understand, "understand", fake)

    runpy.run_module("app.demo", run_name="__main__")
    c = TestClient(app)
    assert c.post("/api/login", json={"login": "demo@vibecheck.local", "password": "demo-shop"}).status_code == 200
    d = c.get("/api/reviews?days=14").json()
    assert d["count"] > 50 and len(d["needs"]) >= 3 and c.get("/api/praise").json()


def test_deliver_talks_to_a_mail_server(monkeypatch):
    from app import alerts

    seen = {}

    class Server:
        def __init__(self, host, port, timeout):
            seen["host"] = host

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def starttls(self):
            seen["tls"] = True

        def login(self, user, pw):
            seen["user"] = user

        def send_message(self, m):
            seen["to"], seen["subject"] = m["To"], m["Subject"]

    for k, v in {"SMTP_HOST": "mail", "SMTP_FROM": "a@x.in", "SMTP_USER": "u", "SMTP_PASS": "p"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(alerts.smtplib, "SMTP", Server)
    alerts.deliver("o@x.in", "Hi", "Body")
    assert seen == {"host": "mail", "tls": True, "user": "u", "to": "o@x.in", "subject": "Hi"}


def test_real_clip_through_both_models(tmp_path):
    from app import speech, understand

    if (
        not (speech.MODEL and __import__("os").path.exists(speech.MODEL))
        or not (understand.DIR / "model.onnx").exists()
    ):
        pytest.skip("model files are not in git")
    f = tmp_path / "quiet.wav"
    f.write_bytes(wav(2, amp=0))
    r = speech.transcribe(f)
    assert r["text"] == "" and not r["shape"].strip("0")
