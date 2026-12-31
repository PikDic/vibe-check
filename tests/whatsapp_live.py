"""One real recording through WhatsApp's stand-in, the real speech model and the real review model.
Usage: python tests/whatsapp_live.py WAV"""

import base64
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

H = Path(__file__).parent
sys.path[:0] = [str(H), str(H.parent)]
os.environ["VIBE_DATA"] = tempfile.mkdtemp()
import uvicorn
from fake_whatsapp import FakeWhatsApp
from fastapi.testclient import TestClient

from app.main import app

server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)
url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
with FakeWhatsApp(url + "/whatsapp") as fake:
    n = fake.do("number", connected=True)
    os.environ |= {
        "WA_PHONE_ID": n["phone_number_id"],
        "WA_TOKEN": n["token"],
        "WA_APP_SECRET": "fake-secret",
        "WA_VERIFY": "fake-verify",
        "WA_NUMBER": "919800000000",
        "WA_GRAPH": fake.url,
    }
    owner = TestClient(app)
    owner.post("/api/signup", json={"shop": "Ravi Salon", "login": "live", "password": "longenough"})
    code = owner.get("/api/me").json()["spots"][0]["code"]

    def wait_for(count):
        start = time.time()
        while len(fake.sent) < count and time.time() - start < 60:
            time.sleep(0.1)
        assert len(fake.sent) >= count, "no answer in 60 seconds"
        return f"{time.time() - start:.1f}s: {fake.sent[-1].get('text') or fake.sent[-1]['interactive']['body']}"

    fake.do("say", to=n["phone_number_id"], text=f"Hi ({code})")
    print("scan ->", wait_for(1))
    fake.do("say", to=n["phone_number_id"], audio=base64.b64encode(Path(sys.argv[1]).read_bytes()).decode())
    print("voice ->", wait_for(2))
    r = owner.get("/api/reviews").json()["reviews"][0]
    print("heard:", r["text"], "|", r["mood"], r["topics"], r["serious"])
server.should_exit = True
