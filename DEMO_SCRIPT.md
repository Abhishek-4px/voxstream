# voxstream demo script (~2.5 min)

Server is running at http://localhost:8765 and is warmed up. Dry run on a quiet machine: baseline 612 ms → voxstream 319 ms (48% lower), RTF p50 0.23. Your on-screen numbers will differ; read those, not these.

## 0:00 — Intro (README tab)
"This is voxstream, a streaming text-to-speech serving layer. The acoustic model is the open-weights Kokoro-82M. What I built is the streaming engine around it: the chunker, the WebSocket and HTTP API, and the live latency measurement you're about to see."

## 0:20 — Live streaming (dashboard tab)
Leave "Stream text like an LLM" ticked, click **Speak**.
"Text arrives at 25 tokens a second, like an LLM. The engine cuts at the first clause break and starts synthesizing while the rest is still arriving, so you hear audio before the sentence is finished."
Point at the chunk timeline: "Blue is synthesis, brown is each chunk's audio. The green line is first audio."

## 0:55 — The enhancement (A/B panel)
Pairs = 6, click **Run A/B**.
"Baseline is stock behaviour: one synthesis call over the whole text. voxstream flushes the first chunk early. Requests alternate, so load hits both equally."
When done, read the three numbers off the screen: "Baseline [X] ms, voxstream [Y] ms, [Z] percent lower."

## 1:30 — Concurrency (Sweep 1→8)
Click **Sweep 1→8**.
"Now concurrent streams. Latency climbs and RTF passes 1 as the CPU saturates. This is CPU-only ONNX Runtime; I haven't built a GPU path."

## 2:00 — Close (README "Gaps" / docs/ARCHITECTURE.md)
"Against your spec I'm not at 50 to 100 ms on this hardware, and there's no voice cloning in this repo yet, and no Arabic, Korean, German or Vietnamese. The plan is to fine-tune a proven open cloning model, LuxTTS or F5-TTS class, on rented GPUs and serve it through this layer, with ONNX and TensorRT and benchmarks on your hardware."

## Optional Part 1 — ONLY if you can show the evidence on screen
"I've also trained TTS from scratch at [hackathon]: [architecture], [dataset], [result]. Repo and samples here." Skip entirely if you can't open the repo and play samples.

## Don't
- Don't quote numbers you haven't just read off the screen.
- "I trained" = only the hackathon model. "I built" = voxstream.
- If asked about cloning or other languages in voxstream: "not built yet."
