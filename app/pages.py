"""The HTML pages and the printed code."""

import io

import segno
from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse

from . import db as D
from .common import (
    STATIC,
    base,
    spot_by_code,
)

router = APIRouter()


def page(n):
    return FileResponse(STATIC / n, media_type="text/html", headers={"Cache-Control": "no-cache"})


@router.get("/")
def home():
    return page("owner.html")


@router.get("/r/{code}")
def record_page(code: str):
    return page("record.html")


@router.get("/poster/{code}")
def poster_page(code: str):
    return page("poster.html")


@router.get("/healthz")
def health():
    return {"ok": True}


@router.get("/qr/{code}.svg")
def qr(code: str, req: Request, web: bool = False):
    with D.db() as c:
        spot_by_code(c, code)
    b = io.BytesIO()
    segno.make(f"{base(req)}/{'r' if web else 'w'}/{code}", error="m").save(
        b, kind="svg", scale=8, border=2, dark="#1b1306", light="#ffffff", omitsize=True
    )
    return Response(b.getvalue(), media_type="image/svg+xml")
