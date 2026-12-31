"""Training rows from real people's words -> model/real/train.jsonl. Nothing from the 'report' half, nor anyone who speaks in it.
Sources and licences: model/real/SOURCES.md. Usage: python model/build_real.py SAFER_PARQUET AMAZON_TXT"""

import json
import pathlib
import random
import re
import sys
import unicodedata

import pandas as pd

H = pathlib.Path(__file__).parent
sys.path.insert(0, str(H.parent))
from app.translit import romanize
from app.understand import norm, words

R = random.Random(4)
lines = lambda p: [json.loads(l) for l in open(p)]
real = lines(H / "real/real.jsonl")
key = lambda t: frozenset(w for w in norm(t).split() if len(w) > 3)
kept = [key(r["t"]) for r in real if r["half"] == "report"]
near = lambda t: any(len(key(t) & k) > 0.6 * max(1, min(len(key(t)), len(k))) and len(k) > 2 for k in kept)
KIND = [
    (3, r"humiliat|insult|abus|slap|hit me"),
    (5, r"\bfly\b|\bhair\b|\bbug\b|roach|worm"),
    (6, r"manager|शिकायत"),
    (4, r"refund|theft|stole|वापस|भरोसा"),
    (2, r"\bfires?\b|flame|explod|shatter|shock|smoke|\bgas\b|melt|spark|burst|hot\b|करंट|जलते"),
    (1, r"."),
]


def aloud(t):
    """Hindi in the speech model's spelling: "mainne", "vaapas", "aapse"."""
    t = romanize(unicodedata.normalize("NFC", t).replace("ज\u093c", "ज़").replace("फ\u093c", "फ"), True)
    t = re.sub(r"(?<=[aeiou])([b-df-hj-np-tv-z]h?)a([b-df-hj-np-tv-z]h?[aeiou])", r"\1\2", t)
    return re.sub(r"\bhun\b", "hoon", t)


kind = lambda t: next(k for k, rx in KIND if re.search(rx, t, re.I))
heard = {r["id"]: r["heard"] for r in lines(H / "real/heard.jsonl")}  # the improve half, written by the speech model
out = []


same = {norm(r["t"]) for r in real if r["half"] == "report"}


def add(t, o, a, s, src, times=1):
    if norm(t) in same:  # stock sentences such as "Will not be back." turn up twice in the source
        return
    out.extend([dict(t=norm(t), o=o, a=a, s=s, src=src)] * times)


for r in real:
    if r["half"] == "improve":
        s = kind(r["t"]) if r["s"] == 1 else r["s"]
        add(r["t"], r["o"] if r["src"] != "safer" else 0, r["a"], s, "real_" + r["src"], 3)
        if r["src"].startswith("voice"):
            for t in (romanize(r["t"]), aloud(r["t"]), heard.get(r["id"])):
                if t:
                    add(t, r["o"], r["a"], s, "real_" + r["src"], 3)
for r in lines(H / "real/more_voice.jsonl"):
    for t in (r["t"], romanize(r["t"]), aloud(r["t"])):
        add(t, r["o"], r["a"], r["s"], "real_voice_product", 2)
for l in open(sys.argv[2], encoding="utf8"):
    t, y = l.rstrip("\n").split("\t")
    if len(t.split()) <= 40:
        add(t, 2 * int(y), [-1] * 6, -1 if words(t) else 0, "real_amazon", 2)
d = pd.read_parquet(sys.argv[1], columns=["text", "words", "victim_severity", "submitter_category"])
d = d[d.words.between(6, 32) & d.submitter_category.str.contains("Consumer")].drop_duplicates("text")
hurt = d.victim_severity.str.startswith("Injury") & (d.victim_severity != "Injury, Level of care not known")
risk = d.text.str.contains(
    r"\bfires?\b|flame|explod|shatter|electric shock|shocked|gas leak|smok(?:e|ing)|burst", case=False
)
for some, n in ((d[hurt & ~risk], 700), (d[risk], 700)):
    for t in some.sample(frac=1, random_state=5).text.tolist()[:n]:
        t = " ".join(t.split())
        if not near(t):
            add(t, 0, [-1] * 6, kind(t), "real_safer")
for r in lines(H / "data/train.jsonl"):
    if re.search("[\u0900-\u097f]", r["t"]):
        add(aloud(r["t"]), r["o"], r["a"], -1, "aloud_" + r["src"])
R.shuffle(out)
with open(H / "real/train.jsonl", "w") as f:
    f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
print(
    len(out),
    pd.Series([r["src"] for r in out]).value_counts().to_dict(),
    pd.Series([r["s"] for r in out]).value_counts().to_dict(),
)
