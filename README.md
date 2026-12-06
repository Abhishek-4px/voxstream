# voxstream

A streaming text-to-speech **serving layer**: incremental text (e.g. LLM token deltas) in, low-latency audio chunks out, over WebSocket or HTTP, with a live dashboard that measures time-to-first-audio (TTFA), real-time factor (RTF) and concurrency scaling as you watch.

> **What this is, and isn't.** The acoustic model is the open-weights [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0) run through ONNX Runtime. **I did not train it.** What I built is the streaming engine around it: clause-aware chunking of incremental text, the threaded synth pipeline, the WebSocket/HTTP API, and the measurement + dashboard. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the exact split and the list of gaps against a full production-TTS spec (no voice cloning yet, no Arabic/Korean/German/Vietnamese, CPU only).

## Run

The server has no auth and binds to 127.0.0.1 by default; WebSocket connections are same-origin only. Put it behind an authenticated proxy before exposing it. Inputs are capped at 2000 chars per utterance.

```bash
./get_models.sh                      # ~340 MB open weights → ./models
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e .
.venv/bin/uvicorn voxstream.server:app --port 8765
# open http://localhost:8765  → Speak / Run benchmark / Sweep 1→8
.venv/bin/python -m voxstream.bench  # headless benchmark → results/bench.json
.venv/bin/python tests/test_chunker.py
```

## API

- `WS /ws/tts` — send `{"type":"start","voice","lang","speed"}`, then `{"type":"text","delta":"…"}` repeatedly, then `{"type":"end"}`. Receive, per chunk, a JSON `chunk` message followed by a binary frame of 24 kHz mono int16 PCM, then a final `done` message with `ttfa_ms`, `rtf`, `audio_ms`.
- `POST /v1/tts` `{"text","voice","lang","speed"}` → `audio/wav`, with `X-TTFA-ms` and `X-RTF` headers.
- `GET /api/info`, `GET /api/stats` — hardware/providers, live CPU / active streams.

## What this adds over stock Kokoro

| Enhancement | Effect | How to see it |
|---|---|---|
| **Clause-aware early-flush chunker** — the first chunk is cut at the first clause/sentence break (≥12 chars) instead of synthesizing the whole text | Lower time-to-first-audio; the rest of the reply synthesizes while the first chunk plays | "What we changed: A/B" panel (baseline vs voxstream, alternating requests) |
| **Incremental-text input** — consumes LLM token deltas; chunking is identical whether text arrives whole or one character at a time | TTS starts before the LLM finishes | `tests/test_chunker.py`, "Stream text like an LLM" toggle |
| **Pipelined synth** — text intake and synthesis overlap; a worker pool serves concurrent streams | Throughput scales with concurrency until CPU saturates | "Sweep 1→8" |
| **Honest instrumentation** — TTFA, RTF, p50/p95 measured per request, load average recorded with each benchmark | Numbers you can audit | `results/bench.json` |

Not changed: the acoustic model and vocoder (upstream Kokoro weights, not retrained).

## Measured results

Apple M5 laptop, Kokoro-82M fp32 on ONNX Runtime **CPU** (no GPU/CoreML path), 24 requests per row, English, 4 short customer-service sentences, text sent whole. Machine load average was 3.8 at start and rose to 18.1 during the run (other apps on the laptop plus this benchmark's own 8 workers), so treat these as a pessimistic floor, not a tuned result.

| Concurrent streams | TTFA p50 | TTFA p95 | RTF p50 | Throughput |
|---|---|---|---|---|
| 1 | 662 ms | 779 ms | 0.30 | 3.3× |
| 2 | 1026 ms | 1304 ms | 0.48 | 4.0× |
| 4 | 2149 ms | 2488 ms | 1.00 | 3.8× |
| 8 | 4824 ms | 6080 ms | 2.29 | 3.3× |

**Against the 50–100 ms TTFA / 0.1–0.2 RTF targets of a production spec: not met on this hardware.** Single-stream RTF ≈ 0.3 is faster than real time, but TTFA is several hundred ms on CPU. Reaching the targets would need a GPU path (CUDA/TensorRT), a smaller first chunk or a few-step model, and a quiet machine; none of that is built or measured here. Early-flush chunking cut TTFA by 38% vs. whole-text synthesis in the in-app A/B on the same machine (3 alternating pairs, loaded laptop; rerun it yourself).

## Languages

English (US/UK), Spanish, French, Hindi, Italian, Portuguese, Japanese, Mandarin (Kokoro voice sets). Not covered: Arabic, Korean, German, Vietnamese.

## Credits

Kokoro-82M by hexgrad; ONNX runtime wrapper `kokoro-onnx` by thewh1teagle. LuxTTS (ysharma3501) was studied as an architecture reference for few-step, voice-cloning TTS and is **not** integrated.
