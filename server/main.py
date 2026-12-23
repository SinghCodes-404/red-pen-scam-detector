"""The web API. Messages are checked in memory and never stored or logged.

    uvicorn server.main:app --port 8017
"""
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from detector.service import Detector

ROOT = Path(__file__).parents[1]
PER_MINUTE = int(os.environ.get("CHECKS_PER_MINUTE", "30"))
state, recent = {}, defaultdict(deque)


@asynccontextmanager
async def lifespan(app):
    state["detector"] = Detector(ROOT / "models")
    yield


app = FastAPI(title="Scam detector", lifespan=lifespan)


class CheckRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    look_up: bool = False  # also ask the domain registry and follow the link's redirects


def address_of(request: Request) -> str:
    # On Vercel every request comes from its proxy, which puts the real address in this
    # header and overwrites whatever the visitor sent. Elsewhere anyone could make it up.
    if os.environ.get("VERCEL") and (forwarded := request.headers.get("x-forwarded-for")):
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "?"


def limit(address: str):
    now, calls = time.monotonic(), recent[address]
    while calls and now - calls[0] > 60:
        calls.popleft()
    if len(calls) >= PER_MINUTE:
        raise HTTPException(429, "Too many checks. Wait a minute and try again.")
    calls.append(now)
    if len(recent) > 10_000:
        recent.clear()


@app.post("/api/check")
def check(body: CheckRequest, request: Request):
    limit(address_of(request))
    if not body.text.strip():
        raise HTTPException(422, "Paste a message or a link first.")
    return state["detector"].check(body.text, body.look_up)


@app.get("/api/health")
def health():
    return dict(status="ok", message_model=state["detector"].messages.name)


if (ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True))
