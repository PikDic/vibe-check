"""A stand-in for Meta's Graph API and WhatsApp webhooks, for tests. Python's standard library only.

    python fake_whatsapp.py --port 9100 --webhook http://127.0.0.1:8000/webhook

Point your app's Graph address at http://127.0.0.1:9100. Everything lives in memory. Never use it with real data.
Or from a test: `with FakeWhatsApp(webhook=url) as fake:` then use `fake.url` and `fake.do("say", to=..., ...)`.
"""

import argparse
import base64
import hashlib
import hmac
import itertools
import json
import queue
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DAY = 86400
CODE_LIFE = 30  # seconds
SYNC_WINDOW = DAY
MEDIA_URL_LIFE = 300
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # webhooks go straight to the app under test


class GraphError(Exception):
    def __init__(self, message, code=100, status=400, subcode=None):
        self.status = status
        self.body = dict(error=dict(message=message, type="OAuthException", code=code, fbtrace_id="fake"))
        if subcode:
            self.body["error"]["error_subcode"] = subcode


class FakeWhatsApp:
    def __init__(
        self,
        webhook=None,
        port=0,
        app_id="fake-app",
        app_secret="fake-secret",
        verify_token="fake-verify",
        retries=(0.2, 0.5, 1),
    ):
        self.webhook, self.app_id, self.app_secret = webhook, app_id, app_secret
        self.verify_token, self.retries = verify_token, retries
        self.lock = threading.RLock()
        self.reset()
        handler = type("Handler", (_Handler,), dict(fake=self))
        self.server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.outbox = queue.Queue()

    def reset(self):
        self.numbers, self.codes, self.tokens, self.media, self.media_links = {}, {}, {}, {}, {}
        self.sent, self.deliveries, self.requests = [], [], []
        self.offset, self.ids = 0, itertools.count(1)

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._deliver_all, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()

    def now(self):
        return time.time() + self.offset

    def new_id(self):
        return f"10{next(self.ids):013d}"

    def wamid(self):
        return "wamid.FAKE" + secrets.token_hex(10).upper()

    # --- webhooks, signed and retried the way Meta does ---------------------------------------------------
    def notify(self, number, field, value, times=1, bare=False):
        """Queue one webhook. `bare` leaves out the phone details, as account-level webhooks do."""
        if not bare:
            value = dict(
                messaging_product="whatsapp",
                metadata=dict(display_phone_number=number["display_phone_number"], phone_number_id=number["id"]),
                **value,
            )
        change = dict(field=field, value=value)
        entry = dict(id=number["waba_id"], time=int(self.now()), changes=[change])
        raw = json.dumps(dict(object="whatsapp_business_account", entry=[entry])).encode()
        if not number["subscribed"] and field != "account_update":
            return
        for _ in range(times):
            self.outbox.put(raw)

    def _deliver_all(self):
        while True:
            self.deliver(self.outbox.get())
            self.outbox.task_done()

    def deliver(self, raw):
        record = dict(body=json.loads(raw), answers=[])
        self.deliveries.append(record)
        if not self.webhook:
            return
        for wait in (0, *self.retries):
            time.sleep(wait)
            sign = "sha256=" + hmac.new(self.app_secret.encode(), raw, hashlib.sha256).hexdigest()
            head = {"Content-Type": "application/json", "X-Hub-Signature-256": sign}
            try:
                with LOCAL.open(urllib.request.Request(self.webhook, raw, head), timeout=15) as r:
                    record["answers"].append(r.status)
                    return
            except urllib.error.HTTPError as e:
                record["answers"].append(e.code)
            except OSError as e:
                record["answers"].append(str(e))

    def settle(self):
        """Wait until every queued webhook was delivered or given up on."""
        self.outbox.join()

    # --- what a test can make happen ----------------------------------------------------------------------
    def do(self, action, **kw):
        fn = getattr(self, "do_" + action.replace("-", "_"), None)
        if not fn:
            raise GraphError(f"No such action: {action}", status=404)
        with self.lock:
            return fn(**kw)

    def do_number(
        self,
        display_phone_number="919800000000",
        name="Asha Boutique",
        connected=False,
        on_biz_app=True,
        history="shared",
        threads=(),
        contacts=(),
        chunk=2,
        shuffle=False,
        repeat=1,
        waba_id=None,
    ):
        """Create a business number. `connected` skips sign-up: its token works and webhooks flow at once.

        history: shared | declined | silent (accepted, but nothing ever arrives).
        threads: [{phone?, user_id?, username?, messages: [{me: bool, text, ago: seconds, type?}]}]
        contacts: [{phone, name}]
        """
        id = self.new_id()
        token = "fake-token-" + secrets.token_hex(8)
        self.numbers[id] = n = dict(
            id=id, waba_id=waba_id or self.new_id(), display_phone_number=re.sub(r"\D", "", display_phone_number), name=name,
            on_biz_app=on_biz_app, history=history, threads=list(threads), contacts=list(contacts), chunk=chunk, shuffle=shuffle,
            repeat=repeat, subscribed=connected, joined=self.now() if connected else None, synced=[], last_in={},
        )  # fmt: skip
        self.tokens[token] = dict(waba_id=n["waba_id"], expired=False)
        out = dict(
            phone_number_id=id, waba_id=n["waba_id"], display_phone_number=n["display_phone_number"], token=token
        )
        return dict(out, **self.do_code(n["waba_id"]))

    def do_code(self, waba_id):
        """What the browser gets when the owner finishes the sign-up window."""
        code = "fake-code-" + secrets.token_hex(8)
        self.codes[code] = dict(waba_id=waba_id, until=self.now() + CODE_LIFE)
        for n in self.numbers.values():
            if n["waba_id"] == waba_id and n["on_biz_app"]:
                n.update(joined=self.now(), synced=[])
        return dict(code=code)

    def do_say(
        self,
        to,
        sender="919811111111",
        name="Riya",
        user_id=None,
        username=None,
        text=None,
        audio=None,
        image=None,
        mime_type=None,
        caption=None,
        button=None,
        reply_to=None,
        times=1,
        ago=0,
        id=None,
        hide_phone=False,
    ):
        """A customer writes. One of text, audio, image (both base64) or button {id, title}. `times` repeats the same webhook."""
        n = self.numbers[to]
        m = dict(id=id or self.wamid(), timestamp=str(int(self.now() - ago)))
        contact = dict(profile=dict(name=name))
        if username:
            contact["profile"]["username"] = username
        if not hide_phone:
            m["from"] = contact["wa_id"] = sender
        if user_id:
            m["from_user_id"] = contact["user_id"] = user_id
        if audio or image:
            kind, default = ("audio", "audio/ogg; codecs=opus") if audio else ("image", "image/jpeg")
            info = self.add_media(n, base64.b64decode(audio or image), mime_type or default)
            m.update(type=kind, **{kind: dict(id=info["id"], mime_type=info["mime_type"], sha256=info["sha256"])})
            if audio:
                m["audio"]["voice"] = True
            elif caption:
                m["image"]["caption"] = caption
        elif button:
            m.update(type="interactive", interactive=dict(type="button_reply", button_reply=button))
        else:
            m.update(type="text", text=dict(body=text or "Hi"))
        if reply_to:
            m["context"] = {"from": n["display_phone_number"], "id": reply_to}
        n["last_in"][user_id if hide_phone else sender] = self.now() - ago
        self.notify(n, "messages", dict(contacts=[contact], messages=[m]), times)
        return dict(id=m["id"])

    def do_echo(self, number, to, text, times=1, ago=0):
        """The owner replies from the WhatsApp Business app on their phone."""
        n = self.numbers[number]
        m = {
            "from": n["display_phone_number"],
            "to": to,
            "id": self.wamid(),
            "timestamp": str(int(self.now() - ago)),
            "type": "text",
            "text": {"body": text},
        }
        self.notify(n, "smb_message_echoes", dict(contacts=[dict(wa_id=to)], message_echoes=[m]), times)
        return dict(id=m["id"])

    def do_contact(self, number, phone, name, action="add"):
        """The owner saves, renames or removes somebody in their phone book."""
        n = self.numbers[number]
        c = dict(phone_number=phone, **(dict(full_name=name, first_name=name.split()[0]) if action == "add" else {}))
        self.notify(
            n,
            "smb_app_state_sync",
            dict(
                state_sync=[
                    dict(type="contact", contact=c, action=action, metadata=dict(timestamp=str(int(self.now()))))
                ]
            ),
        )
        return {}

    def do_remove(self, number, reason="ACCOUNT_DISCONNECTED", initiated_by="USER"):
        """The owner disconnects in the app, or the phone was unused for 14 days (reason PRIMARY_INACTIVITY)."""
        n = self.numbers[number]
        value = dict(event="PARTNER_REMOVED", phone_number=n["display_phone_number"],
                     waba_info=dict(waba_id=n["waba_id"], owner_business_id="1"), disconnection_info=dict(reason=reason, initiated_by=initiated_by))  # fmt: skip
        self.notify(n, "account_update", value, bare=True)
        n["subscribed"] = False
        for t in self.tokens.values():
            t["expired"] |= t["waba_id"] == n["waba_id"]
        return {}

    def do_expire(self, waba_id):
        """Every token for this account stops working."""
        for t in self.tokens.values():
            t["expired"] |= t["waba_id"] == waba_id
        return {}

    def do_clock(self, forward):
        """Move the fake's clock forward by this many seconds."""
        self.offset += forward
        return dict(now=self.now())

    def do_again(self, index=-1):
        """Send a webhook that was already delivered once more."""
        self.outbox.put(json.dumps(self.deliveries[index]["body"]).encode())
        return {}

    def do_verify(self):
        """The GET Meta sends when you save the webhook address."""
        challenge = str(random.randint(10**8, 10**9))
        q = urllib.parse.urlencode(
            {"hub.mode": "subscribe", "hub.verify_token": self.verify_token, "hub.challenge": challenge}
        )
        try:
            with LOCAL.open(f"{self.webhook}?{q}", timeout=10) as r:
                return dict(ok=r.read().decode() == challenge)
        except OSError as e:
            return dict(ok=False, why=str(e))

    # --- the Graph API ------------------------------------------------------------------------------------
    def add_media(self, number, data, mime):
        id = self.new_id()
        self.media[id] = dict(
            id=id, waba_id=number["waba_id"], data=data, mime_type=mime, sha256=hashlib.sha256(data).hexdigest()
        )
        return self.media[id]

    def auth(self, token, waba_id=None):
        t = self.tokens.get(token)
        if not t:
            raise GraphError("Invalid OAuth access token - Cannot parse access token", 190, 401)
        if t["expired"]:
            raise GraphError("Error validating access token: Session has expired", 190, 401, 463)
        if waba_id and t["waba_id"] != waba_id:
            raise GraphError(
                "(#200) You do not have the necessary permissions required to send messages on behalf of this WhatsApp Business Account",
                200,
                403,
            )
        return t

    def exchange(self, q):
        if q.get("client_id") != self.app_id or q.get("client_secret") != self.app_secret:
            raise GraphError("Error validating client secret.", 1)
        c = self.codes.pop(q.get("code"), None)
        if not c:
            raise GraphError("This authorization code has been used.", 100, 400, 36009)
        if c["until"] < self.now():
            raise GraphError("This authorization code has expired.", 100, 400, 36007)
        token = "fake-token-" + secrets.token_hex(8)
        self.tokens[token] = dict(waba_id=c["waba_id"], expired=False)
        return dict(access_token=token, token_type="bearer")

    def debug(self, q):
        if q.get("access_token") != f"{self.app_id}|{self.app_secret}":
            raise GraphError("(#100) You must provide an app access token", 100)
        t = self.tokens.get(q.get("input_token"))
        if not t:
            return dict(data=dict(is_valid=False))
        scopes = [
            dict(scope=s, target_ids=[t["waba_id"]])
            for s in ("whatsapp_business_management", "whatsapp_business_messaging")
        ]
        return dict(data=dict(app_id=self.app_id, is_valid=not t["expired"], expires_at=0, granular_scopes=scopes))

    def describe(self, n):
        return dict(id=n["id"], display_phone_number="+" + n["display_phone_number"], verified_name=n["name"], quality_rating="GREEN",
                    is_on_biz_app=n["on_biz_app"], platform_type="CLOUD_API")  # fmt: skip

    def sync(self, n, kind):
        if not n["on_biz_app"] or n["joined"] is None:
            raise GraphError("(#100) This number is not used with the WhatsApp Business app", 100)
        if self.now() - n["joined"] > SYNC_WINDOW:
            raise GraphError("(#2593107) Synchronization can only be requested within 24 hours of onboarding", 2593107)
        if kind in n["synced"]:
            raise GraphError("(#2593108) Synchronization can only be requested once", 2593108)
        n["synced"].append(kind)
        if kind == "smb_app_state_sync":
            for c in n["contacts"]:
                self.do_contact(n["id"], c["phone"], c["name"])
        elif n["history"] == "declined":
            error = dict(code=2593109, title="History sharing is turned off", message="History sharing is turned off",
                         error_data=dict(details="History sharing is turned off by the business"))  # fmt: skip
            self.notify(n, "history", dict(history=[dict(errors=[error])]))
        elif n["history"] == "shared":
            self.send_history(n)
        return dict(messaging_product="whatsapp", request_id=secrets.token_hex(8))

    def send_history(self, n):
        """In three phases (last day, to 90 days, to 180 days) and in chunks, which may arrive shuffled or repeated."""
        now, chunks = self.now(), []
        for phase, (young, old) in enumerate(((0, 1), (1, 90), (90, 180))):
            flat = [(t, m) for t in n["threads"] for m in t["messages"] if young * DAY <= m.get("ago", 0) < old * DAY]
            for i in range(0, len(flat), n["chunk"]):
                chunks.append((phase, flat[i : i + n["chunk"]]))
        chunks = chunks or [(2, [])]
        webhooks = []
        for order, (phase, part) in enumerate(chunks, 1):
            threads = []
            for t, m in part:
                context = {
                    k: v
                    for k, v in (
                        ("wa_id", t.get("phone")),
                        ("user_id", t.get("user_id")),
                        ("username", t.get("username")),
                    )
                    if v
                }
                kind = m.get("type", "text")
                x = dict(
                    id=m.get("id") or self.wamid(),
                    timestamp=str(int(now - m.get("ago", 0))),
                    type=kind,
                    history_context=dict(status="read"),
                )
                m["id"] = x["id"]
                if m.get("me"):
                    x["from"] = n["display_phone_number"]
                    x["to"] = t.get("phone")
                else:
                    x.update({k: v for k, v in (("from", t.get("phone")), ("from_user_id", t.get("user_id"))) if v})
                if kind == "text":
                    x["text"] = dict(body=m.get("text", ""))
                threads.append(dict({"id": t["phone"]} if t.get("phone") else {}, context=context, messages=[x]))
            meta = dict(phase=phase, chunk_order=order, progress=round(100 * order / len(chunks)))
            webhooks.append(dict(history=[dict(metadata=meta, threads=threads)]))
        if n["shuffle"]:
            random.Random(7).shuffle(webhooks)
        for w in webhooks:
            self.notify(n, "history", w, n["repeat"])

    def message(self, n, b):
        if b.get("messaging_product") != "whatsapp":
            raise GraphError("(#100) The parameter messaging_product is required.")
        if b.get("status") == "read":  # also carries the typing indicator
            self.sent.append(dict(b, phone_number_id=n["id"]))
            return dict(success=True)
        to = re.sub(r"\D", "", b.get("to") or "") or b.get("recipient")
        kind = b.get("type", "text")
        if not to or not isinstance(b.get(kind), dict):
            raise GraphError(f"(#100) The parameter {'to' if not to else kind} is required.")
        id = self.wamid()
        self.sent.append(dict(b, phone_number_id=n["id"], id=id))
        open_window = self.now() - n["last_in"].get(to, 0) < DAY
        status = dict(id=id, recipient_id=to, timestamp=str(int(self.now())))
        if kind != "template" and not open_window:
            why = dict(
                code=131047,
                title="Re-engagement message",
                message="More than 24 hours have passed since the recipient last replied",
            )
            self.notify(n, "messages", dict(statuses=[dict(status, status="failed", errors=[why])]))
        else:
            for s in ("sent", "delivered"):
                self.notify(n, "messages", dict(statuses=[dict(status, status=s)]))
        return dict(messaging_product="whatsapp", contacts=[dict(input=b.get("to"), wa_id=to)], messages=[dict(id=id)])

    def graph(self, method, path, q, token, body):
        """One Graph call. `path` has no version in it."""
        if path == "oauth/access_token":
            return self.exchange(q)
        if path == "debug_token":
            return self.debug(q)
        id, _, edge = path.partition("/")
        if id in self.media:
            m = self.media[id]
            self.auth(token, m["waba_id"])
            if method == "DELETE":
                del self.media[id]
                return dict(success=True)
            key = secrets.token_hex(8)
            self.media_links[key] = (id, self.now() + MEDIA_URL_LIFE)
            return dict(
                messaging_product="whatsapp",
                id=id,
                url=f"{self.url}/_media/{key}",
                mime_type=m["mime_type"],
                sha256=m["sha256"],
                file_size=len(m["data"]),
            )
        if id in self.numbers:
            n = self.numbers[id]
            self.auth(token, n["waba_id"])
            if method == "GET" and not edge:
                return self.describe(n)
            if edge == "smb_app_data" and method == "POST":
                return self.sync(n, body.get("sync_type"))
            if edge == "messages" and method == "POST":
                return self.message(n, body)
            if edge == "media" and method == "POST":
                return dict(id=self.add_media(n, body["data"], body["mime_type"])["id"])
        mine = [n for n in self.numbers.values() if n["waba_id"] == id]
        if mine:
            self.auth(token, id)
            if edge == "phone_numbers":
                return dict(data=[self.describe(n) for n in mine])
            if edge == "subscribed_apps":
                if method == "GET":
                    on = mine[0]["subscribed"]
                    return dict(data=[dict(whatsapp_business_api_data=dict(id=self.app_id, name="Fake"))] if on else [])
                for n in mine:
                    n["subscribed"] = method == "POST"
                return dict(success=True)
        raise GraphError(
            f"Unsupported {method.lower()} request. Object '{id}' does not exist or cannot be loaded", 100, 400, 33
        )


SDK = """// Stands in for connect.facebook.net/en_US/sdk.js. The next code comes from POST /_fake/number or /_fake/code.
window.FB = {
  init() {},
  login(callback) {
    const next = window.fakeSignup || {event: 'CANCEL'};
    const data = next.event === 'CANCEL' ? {current_step: 'PHONE_NUMBER_SETUP'} : {waba_id: next.waba_id, phone_number_id: next.phone_number_id};
    const message = {type: 'WA_EMBEDDED_SIGNUP', event: next.event || 'FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING', data};
    window.dispatchEvent(new MessageEvent('message', {origin: 'https://www.facebook.com', data: JSON.stringify(message)}));
    setTimeout(() => callback(next.code ? {authResponse: {code: next.code}} : {status: 'unknown'}), 50);
  },
};
if (window.fbAsyncInit) window.fbAsyncInit();
"""


class _Handler(BaseHTTPRequestHandler):
    fake = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def answer(self, status, body, mime="application/json"):
        raw = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        kind = self.headers.get("Content-Type") or ""
        if "multipart/form-data" in kind:  # only the media upload uses it
            edge = b"--" + re.search(r'boundary="?([^";]+)', kind)[1].encode()
            for part in raw.split(edge):
                head, _, data = part.partition(b"\r\n\r\n")
                if b'name="file"' in head:
                    mime = re.search(rb"(?i)content-type:\s*([^\r\n]+)", head)
                    return dict(
                        data=data.removesuffix(b"\r\n"),
                        mime_type=mime[1].decode() if mime else "application/octet-stream",
                    )
            raise GraphError("(#100) The parameter file is required.")
        if "x-www-form-urlencoded" in kind:
            return dict(urllib.parse.parse_qsl(raw.decode()))
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            raise GraphError("Invalid JSON") from None

    def handle_any(self):
        fake, url = self.fake, urllib.parse.urlsplit(self.path)
        q, path = dict(urllib.parse.parse_qsl(url.query)), url.path.strip("/")
        token = (self.headers.get("Authorization") or "").removeprefix("Bearer ") or q.get("access_token")
        try:
            body = self.body()
            if path == "sdk.js":
                return self.answer(200, SDK, "text/javascript")
            if path.startswith("_media/"):
                id, until = fake.media_links.get(path[7:], (None, 0))
                if id not in fake.media or until < fake.now():
                    return self.answer(404, "{}")
                fake.auth(token, fake.media[id]["waba_id"])
                return self.answer(200, fake.media[id]["data"], fake.media[id]["mime_type"])
            if path.startswith("_fake/"):
                action = path[6:]
                if self.command == "GET":
                    known = dict(sent=fake.sent, deliveries=fake.deliveries, requests=fake.requests)
                    return self.answer(200, known[action]) if action in known else self.answer(404, "{}")
                if action == "reset":
                    fake.reset()
                    return self.answer(200, {})
                if action == "settle":
                    fake.settle()
                    return self.answer(200, {})
                return self.answer(200, fake.do(action, **body))
            path = re.sub(r"^v\d+\.\d+/", "", path)
            fake.requests.append(f"{self.command} {path}")
            with fake.lock:
                return self.answer(
                    200,
                    fake.graph(self.command, path, dict(q, **(body if path.startswith("oauth/") else {})), token, body),
                )
        except GraphError as e:
            self.answer(e.status, e.body)
        except (KeyError, TypeError, ValueError, IndexError) as e:
            self.answer(400, dict(error=dict(message=f"{type(e).__name__}: {e}", code=100)))

    do_GET = do_POST = do_DELETE = handle_any


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="A stand-in for WhatsApp's Cloud API")
    a.add_argument("--port", type=int, default=9100)
    a.add_argument("--webhook", help="your app's webhook address")
    a.add_argument("--app-id", default="fake-app")
    a.add_argument("--app-secret", default="fake-secret")
    a.add_argument("--verify-token", default="fake-verify")
    o = a.parse_args()
    with FakeWhatsApp(o.webhook, o.port, o.app_id, o.app_secret, o.verify_token) as fake:
        print(f"Fake WhatsApp on {fake.url}, webhooks go to {o.webhook or 'nowhere'}", flush=True)
        threading.Event().wait()
