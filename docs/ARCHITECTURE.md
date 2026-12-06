# Architecture

```
LLM tokens ──► Chunker ──► text chunks ──► thread pool ──► Kokoro (ONNX Runtime) ──► int16 PCM ──► WebSocket ──► browser / client
 (deltas)     first chunk     (queue)      N workers        acoustic model + vocoder    per chunk     JSON meta + binary frame
              flushes early
```

## What is mine vs. upstream

| Layer | Source |
|---|---|
| Acoustic model + vocoder (Kokoro-82M, StyleTTS2-family) | upstream, open weights, Apache-2.0 (`hexgrad/Kokoro-82M`, ONNX export via `thewh1teagle/kokoro-onnx`) |
| Incremental-text chunker (clause-aware early flush), streaming pipeline, async/threaded scheduling | this repo (`voxstream/engine.py`) |
| WebSocket + HTTP API, live stats | this repo (`voxstream/server.py`) |
| Latency accounting (TTFA, RTF, p50/p95, concurrency sweep) and the live dashboard | this repo (`voxstream/bench.py`, `ui/index.html`) |

No model was trained here.

## Metric definitions

- **TTFA** (time to first audio): first text delta received → first audio bytes produced (server) / received (browser, includes localhost WebSocket).
- **RTF**: total synthesis time ÷ total audio duration. < 1 means faster than real time; the job spec targets 0.1–0.2.
- **×real-time throughput**: seconds of audio produced per wall-clock second across all concurrent streams.

## Why chunking is the main latency lever here

Kokoro synthesizes a whole phrase per call, so time-to-first-audio is the synth time of the *first chunk*, not of the whole reply. The chunker therefore cuts the first chunk at the earliest clause/sentence boundary (≥12 chars) and later chunks at sentence ends or long clauses, which also gives the model enough context for natural prosody.

## Reference: LuxTTS (not integrated)

[LuxTTS](https://github.com/ysharma3501/LuxTTS) is a distilled ZipVoice-style flow-matching model: a text encoder, a flow-matching decoder run for ~4 sampling steps, and a Vocos vocoder producing 48 kHz audio, with zero-shot voice cloning from a short reference clip. That three-stage split (text encoder → few-step decoder → vocoder) is the right shape for true low-latency streaming with cloning, and the engine interface here (`Engine.stream` taking a text-delta iterator) is where such a backend would plug in. It is **not** wired up in this repo, so this repo makes **no voice-cloning claim**.

## Gaps against a production spec (honest list)

- No voice cloning, no cross-lingual cloning, no emotion/pitch control (speed only).
- Kokoro covers English (US/UK), Spanish, French, Hindi, Italian, Portuguese, Japanese, Mandarin. **Not** Arabic, Korean, German or Vietnamese.
- CPU/ONNX Runtime only; no CUDA/TensorRT path was built or measured.
- Chunk-level streaming (a chunk is generated whole), not sample-level streaming; TTFA floor = synth time of the first chunk.
- Output is 24 kHz.
