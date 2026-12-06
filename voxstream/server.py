"""FastAPI server: WebSocket streaming, HTTP synth, live system stats, benchmark UI."""
from __future__ import annotations

import asyncio
import io
import json
import os
import platform
import subprocess
import wave
from pathlib import Path

import psutil
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from .engine import LANGS, Engine

ROOT = Path(__file__).resolve().parent.parent
MODELS = Path(os.environ.get("VOXSTREAM_MODELS", ROOT / "models"))
MAX_CHARS = 2000  # per utterance / request
app = FastAPI(title="voxstream")
engine: Engine | None = None
active = 0


def get_engine() -> Engine:
    global engine
    if engine is None:
        engine = Engine(MODELS / "kokoro-v1.0.onnx", MODELS / "voices-v1.0.bin", workers=int(os.environ.get("VOXSTREAM_WORKERS", 4)))
    return engine


@app.on_event("startup")
def _start():
    get_engine()
    psutil.cpu_percent()  # prime


def _cpu_name() -> str:
    try:
        return subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    except Exception:
        return platform.processor() or platform.machine()


@app.get("/api/info")
def info():
    e = get_engine()
    return {"model": "Kokoro-82M (ONNX, open weights, Apache-2.0)", "sample_rate": 24000, "cpu": _cpu_name(),
            "cores": psutil.cpu_count(logical=True), "providers": e.k.sess.get_providers(),
            "workers": e.workers, "warmup_ms": round(e.warmup_ms, 1), "os": platform.platform(),
            "langs": {k: {"name": v[0], "voices": e.voices(k)} for k, v in LANGS.items()}}


@app.get("/api/stats")
def stats():
    return {"cpu": psutil.cpu_percent(), "mem": psutil.virtual_memory().percent, "active": active,
            "rss_mb": round(psutil.Process().memory_info().rss / 1e6)}


class Req(BaseModel):
    text: str = Field(max_length=MAX_CHARS)
    voice: str = "af_heart"
    lang: str = "en-us"
    speed: float = Field(1.0, ge=0.5, le=2.0)


@app.post("/v1/tts")
async def tts(r: Req):
    pcm, sr, st = await get_engine().speak(r.text, r.voice, r.speed, r.lang)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr), w.writeframes(pcm)
    h = {"X-TTFA-ms": f"{st['ttfa_ms']:.0f}", "X-RTF": f"{st['rtf']:.3f}"}
    return Response(buf.getvalue(), media_type="audio/wav", headers=h)


@app.websocket("/ws/tts")
async def ws_tts(ws: WebSocket):
    """Client: {"type":"start",voice,lang,speed} then {"type":"text","delta":..}* then {"type":"end"}.
    Server: per chunk a JSON {"type":"chunk",...} then one binary int16 PCM frame; finally {"type":"done",...}."""
    global active
    # same-origin only: blocks cross-site WebSocket hijacking from other web pages
    origin = ws.headers.get("origin")
    if origin and origin.split("://", 1)[-1] != ws.headers.get("host"):
        return await ws.close(code=1008)
    await ws.accept()
    e = get_engine()
    try:
        while True:  # one connection can serve many utterances
            start = await ws.receive_json()
            if start.get("type") != "start":
                continue
            q: asyncio.Queue = asyncio.Queue()

            async def reader():
                sent = 0
                try:
                    while True:
                        m = await ws.receive_json()
                        if m.get("type") == "end":
                            return
                        sent += len(d := str(m.get("delta", "")))
                        if sent > MAX_CHARS:
                            return
                        await q.put(d)
                finally:
                    await q.put(None)  # always terminate the stream

            async def deltas():
                while (d := await q.get()) is not None:
                    yield d

            rd = asyncio.create_task(reader())
            active += 1
            try:
                async for ev in e.stream(deltas(), start.get("voice", "af_heart"), float(start.get("speed", 1.0)), start.get("lang", "en-us"), bool(start.get("early", True))):
                    pcm = ev.pop("pcm", None)
                    await ws.send_text(json.dumps(ev))
                    if pcm:
                        await ws.send_bytes(pcm)
            finally:
                active -= 1
                rd.cancel()
    except WebSocketDisconnect:
        pass


@app.get("/")
def index():
    return FileResponse(ROOT / "ui" / "index.html")
