"""Serious complaints on lines whose patterns were kept out of training: word list alone, model alone, both together.
Usage: python model/evaluate_serious.py   (after build_serious.py; uses the installed model)"""

import json
import pathlib
import sys

H = pathlib.Path(__file__).parent
sys.path.insert(0, str(H.parent))
from app import understand as U

rows = [json.loads(l) for l in open(H / "data/serious_dev.jsonl")]
happy = [r for r in map(json.loads, open(H / "data/test.jsonl")) if r["o"] == 2 and len(r["t"].split()) <= 16]


def three(t):
    scores, kinds = U.predict([t])
    mood = U.MOODS[int(scores[0][0].argmax())]
    return bool(U.words(t, mood)), 1 - kinds[0][0] >= U.SERIOUS_AT, bool(U.serious(t, mood, kinds[0]))


print(f"{'':34}{'words':>8}{'model':>8}{'both':>8}")
for name, some in (
    ("serious, caught", [r for r in rows if r["s"]]),
    ("harmless look-alikes, flagged", [r for r in rows if not r["s"]]),
    ("real happy reviews, flagged", happy),
):
    hits = [three(r["t"]) for r in some]
    print(f"{name + f' ({len(some)})':34}" + "".join(f"{sum(h[k] for h in hits):8}" for k in range(3)))
