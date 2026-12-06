"""Streaming TTS engine: incremental text in, PCM chunks out, per-chunk timing.

The acoustic model is an open-source one (Kokoro-82M via ONNX Runtime). What this
module adds is the streaming layer: LLM-delta chunking, a threaded synth
pipeline, and honest latency accounting (TTFA / RTF) measured around every call.
"""
from __future__ import annotations

import asyncio
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import AsyncIterator

import numpy as np

# Kokoro language codes -> voice-name prefixes it ships (see README for gaps vs the job spec)
LANGS = {
    "en-us": ("English (US)", ("af_", "am_")),
    "en-gb": ("English (UK)", ("bf_", "bm_")),
    "es": ("Spanish", ("ef_", "em_")),
    "fr-fr": ("French", ("ff_",)),
    "hi": ("Hindi", ("hf_", "hm_")),
    "it": ("Italian", ("if_", "im_")),
    "pt-br": ("Portuguese", ("pf_", "pm_")),
    "ja": ("Japanese", ("jf_", "jm_")),
    "cmn": ("Mandarin", ("zf_", "zm_")),
}

_SENT = re.compile(r"[.!?。！？।]+(?=\s|$)")
_CLAUSE = re.compile(r"[,;:—–，、；：](?=\s|$)")


class Chunker:
    """Turns an incremental text stream into speakable chunks.

    The first chunk flushes early (at a clause break once `first_min` chars are
    buffered) so time-to-first-audio does not wait for a whole sentence.
    """

    def __init__(self, first_min: int = 12, clause_min: int = 70, max_len: int = 220):
        self.buf, self.first, self.first_min, self.clause_min, self.max_len = "", True, first_min, clause_min, max_len

    def _cut(self) -> int | None:
        thr = self.first_min if self.first else self.clause_min
        ends = [m.end() for m in _SENT.finditer(self.buf) if m.end() >= 8]
        ends += [m.end() for m in _CLAUSE.finditer(self.buf) if m.end() >= thr]
        if ends:
            return min(ends)
        if len(self.buf) >= self.max_len:
            return self.buf.rfind(" ", 0, self.max_len) + 1 or self.max_len
        return None

    def feed(self, delta: str) -> list[str]:
        self.buf += delta
        out = []
        while (i := self._cut()) is not None:
            piece, self.buf = self.buf[:i].strip(), self.buf[i:].lstrip()
            if piece:
                out.append(piece)
                self.first = False
        return out

    def flush(self) -> list[str]:
        piece, self.buf = self.buf.strip(), ""
        return [piece] if piece else []


class Engine:
    def __init__(self, model: str | Path, voices: str | Path, workers: int = 4):
        from kokoro_onnx import Kokoro

        self.k = Kokoro(str(model), str(voices))
        self.pool = ThreadPoolExecutor(workers)
        self.workers = workers
        self.warmup_ms = self._warm()

    def _warm(self) -> float:
        t = time.perf_counter()
        self.k.create("Warm up.", voice=self.voices()[0], lang="en-us")
        return (time.perf_counter() - t) * 1000

    def voices(self, lang: str | None = None) -> list[str]:
        v = self.k.get_voices()
        if lang and lang in LANGS:
            v = [x for x in v if x.startswith(LANGS[lang][1])]
        return v

    def _synth(self, text: str, voice: str, speed: float, lang: str):
        speed = min(2.0, max(0.5, speed))
        t = time.perf_counter()
        pcm, sr = self.k.create(text, voice=voice, speed=speed, lang=lang)
        return pcm, sr, (time.perf_counter() - t) * 1000

    async def stream(self, deltas: AsyncIterator[str], voice: str, speed: float = 1.0, lang: str = "en-us", early: bool = True):
        """Yield chunk dicts as audio is produced; the last dict has type='done' with totals."""
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        t0 = None  # set when the first text delta arrives

        async def pump():
            nonlocal t0
            # early=False is the baseline: one synth call over the whole text (what stock kokoro.create does)
            ch = Chunker() if early else Chunker(10**9, 10**9, 2000)
            async for d in deltas:
                t0 = t0 or time.perf_counter()
                for c in ch.feed(d):
                    await q.put(c)
            t0 = t0 or time.perf_counter()
            for c in ch.flush():
                await q.put(c)
            await q.put(None)

        task = asyncio.create_task(pump())
        n, audio_ms, synth_ms, ttfa = 0, 0.0, 0.0, None
        try:
            while (text := await q.get()) is not None:
                pcm, sr, ms = await loop.run_in_executor(self.pool, self._synth, text, voice, speed, lang)
                now = time.perf_counter()
                ttfa = ttfa if ttfa is not None else (now - t0) * 1000
                dur = len(pcm) / sr * 1000
                audio_ms, synth_ms, n = audio_ms + dur, synth_ms + ms, n + 1
                yield {"type": "chunk", "text": text, "sr": sr, "synth_ms": ms, "audio_ms": dur,
                       "t_ms": (now - t0) * 1000,
                       "pcm": (np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()}
            await task
        finally:
            task.cancel()
        yield {"type": "done", "ttfa_ms": ttfa, "audio_ms": audio_ms, "synth_ms": synth_ms,
               "rtf": synth_ms / audio_ms if audio_ms else None, "chunks": n,
               "wall_ms": (time.perf_counter() - t0) * 1000 if t0 else 0}

    async def speak(self, text: str, voice: str, speed: float = 1.0, lang: str = "en-us"):
        """Non-incremental convenience: whole text in, (pcm int16 bytes, sr, stats) out."""
        async def one():
            yield text

        pcm, sr, stats = b"", 24000, {}
        async for ev in self.stream(one(), voice, speed, lang):
            if ev["type"] == "chunk":
                pcm, sr = pcm + ev["pcm"], ev["sr"]
            else:
                stats = ev
        return pcm, sr, stats
