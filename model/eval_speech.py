"""Speech checks. Usage: python model/eval_speech.py make PIPER_DIR WAV_DIR | mucs PARQUET WAV_DIR | run WAV_DIR
'make' reads speech_test.tsv in 3 synthetic voices, clean and with crowd-like noise. 'mucs' saves short real clips.
'run' transcribes everything with VIBE_ASR and scores mood and topics with VIBE_MODEL."""

import json
import pathlib
import re
import sys
import time
import wave

import numpy as np

H = pathlib.Path(__file__).parent
sys.path[:0] = [str(H.parent), str(H)]
NOISE = [None, 10, 5]  # signal-to-noise, dB


def save(p, x):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def lines():
    for l in open(H / "speech_test.tsv"):
        if not l.startswith("#"):
            t, o, a = l.rstrip("\n").split("\t")
            yield t, o, {x[:-1]: "good" if x[-1] == "+" else "bad" for x in a.split()}


def make(piper, out):
    from piper import PiperVoice

    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(3)
    clean = []
    for f in sorted(pathlib.Path(piper).rglob("*.onnx")):
        v = PiperVoice.load(str(f))
        name = f.stem.split("-")[1]
        for i, (t, _, _) in enumerate(lines()):
            c = list(v.synthesize(t))
            x = np.concatenate([k.audio_float_array for k in c])
            r = c[0].sample_rate
            clean.append((name, i, np.interp(np.arange(0, len(x), r / 16000), np.arange(len(x)), x) * 0.6))
    # Crowd noise = many of the other clips on top of each other.
    n = 16000 * 8
    crowd = np.zeros(n)
    for _ in range(24):
        x = clean[rng.integers(len(clean))][2]
        s = rng.integers(n)
        crowd += np.roll(np.pad(x, (0, max(0, n - len(x))))[:n], s)
    for name, i, x in clean:
        for db in NOISE:
            y = x
            if db is not None:
                c = crowd[: len(x)] if len(x) <= n else np.resize(crowd, len(x))
                y = x + c * np.sqrt((x**2).mean() / (c**2).mean() / 10 ** (db / 10))
            save(out / f"{i:02d}_{name}_{'clean' if db is None else db}.wav", y)
    print(len(clean) * len(NOISE), "clips")


def mucs(parquet, out, n=80):
    import io

    import pyarrow.parquet as q
    import soundfile as sf

    out.mkdir(parents=True, exist_ok=True)
    ref = {}
    for b in q.ParquetFile(parquet).iter_batches(64, columns=["audio", "transcript"]):
        for r in b.to_pylist():
            x, sr = sf.read(io.BytesIO(r["audio"]["bytes"]))
            if 1.5 < len(x) / sr <= 5.5 and len(ref) < n:
                ref[f"m{len(ref):03d}.wav"] = r["transcript"]
                save(out / f"m{len(ref) - 1:03d}.wav", x)
        if len(ref) >= n:
            break
    json.dump(ref, open(out / "ref.json", "w"), ensure_ascii=False)
    print(len(ref), "clips")


def run(d):
    import jiwer

    from app import speech
    from app.translit import romanize
    from app.understand import understand

    key = lambda t: re.sub(
        r"(.)\1+", r"\1", re.sub(r"[^a-z0-9 ]", "", romanize(t).lower()).replace("v", "w").replace("ph", "f")
    )  # forgive spelling variants of the same sound
    t0, secs, n = time.time(), 0, 0
    if (d / "ref.json").exists():
        ref = json.load(open(d / "ref.json"))
        hyp = {}
        for f in ref:
            r = speech.transcribe(d / f)
            hyp[f] = r["text"]
            secs += r["seconds"]
            n += 1
        a, b = [key(ref[f]) for f in ref], [key(hyp[f]) or "-" for f in ref]
        print("character error rate, spelling-tolerant:", round(jiwer.cer(a, b), 3), "| clips", n)
        for x, y in list(zip(a, b))[:4]:
            print("  ref", x, "\n  got", y)
    else:
        L = list(lines())
        s = {}
        for f in sorted(d.glob("*.wav")):
            i, voice, db = f.stem.split("_")
            r = speech.transcribe(f)
            u = understand(r["text"])
            t, o, a = L[int(i)]
            secs += r["seconds"]
            n += 1
            c = s.setdefault(db, [0, 0, 0, 0, 0, 0])
            c[0] += 1
            c[1] += u["mood"] == o
            g, p = set(a.items()), set(u["topics"].items())
            c[2] += len(g & p)
            c[3] += len(p - g)
            c[4] += len(g - p)
            c[5] += not r["text"]
            if db == "clean" and voice == "rohan":
                print("  ", t, "->", r["text"], "|", u["mood"], u["topics"])
        for db, (k, m, tp, fp, fn, e) in s.items():
            print(
                f"{db}: {k} clips, mood right {m / k:.0%}, topics F1 {2 * tp / max(1, 2 * tp + fp + fn):.2f}, nothing heard {e}"
            )
    print(f"{(time.time() - t0) / n:.2f}s per clip of {secs / n:.1f}s")


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "make":
        make(a[2], pathlib.Path(a[3]))
    elif a[1] == "mucs":
        mucs(a[2], pathlib.Path(a[3]))
    else:
        run(pathlib.Path(a[2]))
