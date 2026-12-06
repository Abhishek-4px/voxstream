"""Headless benchmark: python -m voxstream.bench [--conc 1,2,4,8] [--n 24]. Writes results/bench.json."""
import argparse, asyncio, json, os, platform, statistics as st, time
from pathlib import Path

from .engine import Engine

TEXTS = [
    "Good morning, thanks for calling. How can I help you today?",
    "Your order has shipped, and it should arrive on Thursday afternoon.",
    "Sure, I can reschedule that appointment for next week, just give me a moment.",
    "The quick brown fox jumps over the lazy dog, and then takes a long nap in the sun.",
]


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p / 100 * (len(xs) - 1)))]


async def run(e, n, conc, voice, lang):
    sem, rows = asyncio.Semaphore(conc), []

    async def one(i):
        async with sem:
            _, _, s = await e.speak(TEXTS[i % len(TEXTS)], voice, 1.0, lang)
            rows.append(s)

    t = time.perf_counter()
    await asyncio.gather(*(one(i) for i in range(n)))
    wall = time.perf_counter() - t
    tt, rt = [r["ttfa_ms"] for r in rows], [r["rtf"] for r in rows]
    return {"concurrency": conc, "requests": n, "ttfa_p50_ms": pct(tt, 50), "ttfa_p95_ms": pct(tt, 95),
            "rtf_p50": pct(rt, 50), "rtf_p95": pct(rt, 95),
            "throughput_x_realtime": sum(r["audio_ms"] for r in rows) / 1000 / wall}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conc", default="1,2,4,8"); ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--voice", default="af_heart"); ap.add_argument("--lang", default="en-us")
    a = ap.parse_args()
    m = Path(os.environ.get("VOXSTREAM_MODELS", Path(__file__).parent.parent / "models"))
    load0 = os.getloadavg()[0]
    e = Engine(m / "kokoro-v1.0.onnx", m / "voices-v1.0.bin", workers=8)
    res = [await run(e, a.n, int(c), a.voice, a.lang) for c in a.conc.split(",")]
    out = {"model": "Kokoro-82M ONNX (fp32, CPU)", "machine": platform.platform(), "load_avg_1m_after": os.getloadavg()[0], "load_avg_1m_before": load0, "results": res}
    Path("results").mkdir(exist_ok=True); Path("results/bench.json").write_text(json.dumps(out, indent=2))
    print(f"load avg before/after: {load0:.1f}/{os.getloadavg()[0]:.1f}")
    print(f"{'conc':>4} {'TTFA p50':>9} {'TTFA p95':>9} {'RTF p50':>8} {'x realtime':>10}")
    for r in res:
        print(f"{r['concurrency']:>4} {r['ttfa_p50_ms']:>8.0f}ms {r['ttfa_p95_ms']:>8.0f}ms {r['rtf_p50']:>8.3f} {r['throughput_x_realtime']:>9.1f}x")


if __name__ == "__main__":
    asyncio.run(main())
