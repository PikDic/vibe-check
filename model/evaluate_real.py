"""Real people's words (model/real/real.jsonl, read and labelled by hand before the model saw them).
Usage: python model/evaluate_real.py report|improve [CLIP_DIR]   CLIP_DIR also scores the spoken half from its sound."""

import collections
import json
import pathlib
import sys

H = pathlib.Path(__file__).parent
sys.path.insert(0, str(H.parent))
from app import understand as U

half, clips = sys.argv[1], pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
rows = [r for r in map(json.loads, open(H / "real/real.jsonl")) if r["half"] == half]
CODE = {"bad": 1, "good": 2}


def score(name, rows, texts):
    n = collections.Counter()
    wrong = []
    for r, t in zip(rows, texts):
        u = U.understand(t)
        o = U.MOODS.index(u["mood"]) if u["mood"] else -1
        if r["o"] >= 0:
            n["mood"] += 1
            n["mood_ok"] += o == r["o"]
            n["opposite"] += {o, r["o"]} == {0, 2}
        for k, g in zip(U.ASPECTS, r["a"]):
            if g >= 0:
                p = CODE.get(u["topics"].get(k), 0)
                n["tp"] += p == g > 0
                n["fp"] += p > 0 and p != g
                n["fn"] += g > 0 and p != g
        if r["s"] >= 0:
            n["serious" if r["s"] else "harmless"] += 1
            n["caught" if r["s"] else "false"] += bool(u["serious"])
        if (r["o"] >= 0 and o != r["o"]) or (r["s"] >= 0 and bool(u["serious"]) != r["s"]):
            wrong.append((r["id"], r["o"], o, r["s"], u["serious"], t))
    f = 2 * n["tp"] / max(1, 2 * n["tp"] + n["fp"] + n["fn"])
    print(
        f"{name:24} mood {n['mood_ok']}/{n['mood']} (opposite {n['opposite']})  topic F1 {f:.3f} ({n['tp'] + n['fn']})"
        f"  serious {n['caught']}/{n['serious']}  false alarms {n['false']}/{n['harmless']}"
    )
    return wrong


bad = {}
for s in ("yelp", "safer", "voice_service", "voice_product"):
    some = [r for r in rows if r["src"] == s]
    bad[s] = score(s, some, [r["t"] for r in some])
    if clips and s.startswith("voice"):
        from app.speech import transcribe

        heard = [transcribe(str(clips / f"{r['id']}.wav"), 30)["text"] for r in some]
        bad[s + "_heard"] = score(s + ", from sound", some, heard)
if half == "improve" or "-v" in sys.argv:
    for s, w in bad.items():
        for x in w:
            print(s, *x, sep=" | ")
