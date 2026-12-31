import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import account, customer, jobs, pages, reviews, shop, whatsapp
from . import db as D
from .common import STATIC


@asynccontextmanager
async def life(app):
    D.init()
    stop = threading.Event()
    t = None
    if os.environ.get("VIBE_WORKER", "1") == "1":
        t = threading.Thread(target=jobs.loop, args=(stop,), daemon=True)
        t.start()
    yield
    stop.set()
    jobs.wake.set()
    if t:
        t.join(10)


app = FastAPI(title="VibeCheck", lifespan=life, docs_url=None, redoc_url=None)


@app.middleware("http")
async def headers(req, call_next):
    r = await call_next(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    if req.url.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")
    return r


for part in (pages, customer, account, shop, reviews, whatsapp):
    app.include_router(part.router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
