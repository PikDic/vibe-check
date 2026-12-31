"""Builds model/data/*.jsonl. Real reviews (M-ABSA, IndicSentiment) + spoken-style lines from phrases.py.
Row: {t: text, o: overall 0 unhappy/1 mixed/2 happy or -1 unknown, a: [per aspect 0 none/1 bad/2 good, or -1 unknown], src}"""

import ast
import json
import pathlib
import random
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).parent), str(pathlib.Path(__file__).parent.parent)]
import phrases as P

from app.translit import romanize, speechy

RAW = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)
ASPECTS = ["staff", "wait", "quality", "price", "clean", "place"]
R = random.Random(7)


def norm(t):
    t = re.sub(r"[^\w\s'\u0900-\u097F]", " ", t.lower())  # speech has no punctuation
    return re.sub(r"\s+", " ", t).strip()


WAIT = re.compile(
    r"\b(wait\w*|slow\w*|minutes?|hours?|quick\w*|fast|prompt\w*|late|delay\w*|forever|queue|on time|speed\w*)\b", re.I
)


def aspect_of(cat, en):
    e, _, a = cat.partition(" ")
    if a == "prices":
        return "price"
    if a == "cleanliness":
        return "clean"
    if e == "service":
        return "wait" if WAIT.search(en) else "staff"
    if e in ("food", "drinks", "food_drinks") and a in ("quality", "style_options", "general"):
        return "quality"
    if e in ("ambience", "location"):
        return "place"
    if e in ("rooms", "facilities", "hotel", "room_amenities") and a in ("comfort", "design_features"):
        return "place"
    if a == "quality":
        return "quality"
    return None  # "X general": only counts to overall


def triples(y):
    try:
        return ast.literal_eval(y)
    except SyntaxError:
        return []  # a few rows have an unescaped quote


def mabsa(split):
    out = []
    for dom in ("restaurant", "hotel", "food"):
        en, hi = [
            [l.rstrip("\n").split("####", 1) for l in open(RAW / f"mabsa/{dom}/{lg}/{split}.txt") if "####" in l]
            for lg in ("en", "hi")
        ]
        aligned = len(en) == len(hi)
        for lg, rows in (("en", en), ("hi", hi)):
            for i, (t, y) in enumerate(rows):
                y = triples(y)
                if not y:
                    continue
                ref = en[i][0] if aligned else t
                s = {}
                for _, cat, pol in y:
                    k = aspect_of(cat, ref)
                    if k and pol in ("positive", "negative"):
                        s.setdefault(k, set()).add(pol)
                pols = {p for *_, p in y}
                o = 2 if pols == {"positive"} else 0 if pols == {"negative"} else 1
                a = [0 if k not in s else -1 if len(s[k]) > 1 else 2 if "positive" in s[k] else 1 for k in ASPECTS]
                if len(norm(t).split()) > 30:
                    continue  # five seconds is short
                if lg == "en":
                    out.append(dict(t=norm(t), o=o, a=a, src="mabsa-en"))
                else:
                    out.append(dict(t=norm(romanize(t, i % 2 == 0)), o=o, a=a, src="mabsa-hinglish"))
                    if split != "train" or i % 3 == 0:
                        out.append(dict(t=norm(t), o=o, a=a, src="mabsa-hi"))
    return out


def indic(split):
    out = []
    for i, l in enumerate(open(RAW / f"indic/data/{split}/hi.json")):
        r = json.loads(l)
        if r["LABEL"] not in ("Positive", "Negative"):
            continue
        o = 2 if r["LABEL"] == "Positive" else 0
        for t, s in (
            (r["ENGLISH REVIEW"], "indic-en"),
            (r["INDIC REVIEW"], "indic-hi"),
            (romanize(r["INDIC REVIEW"], i % 2 == 0), "indic-hinglish"),
        ):
            if t and len(norm(t).split()) <= 35:
                out.append(dict(t=norm(t), o=o, a=[-1] * 6, src=s))
    return out


def sp(s):
    return s.split("|")


def fragment(k, pos):
    """One spoken clause about aspect k."""
    sign = "+" if pos else "-"
    if R.random() < 0.5:
        return R.choice(sp((P.H if R.random() < 0.65 else P.E)[k + sign]))
    if R.random() < 0.65:
        return R.choice(sp(P.SUBJ_H[k])) + " " + R.choice(P.GOOD_H if pos else P.BAD_H)
    return R.choice(sp(P.SUBJ_E[k])) + " " + R.choice(P.GOOD_E if pos else P.BAD_E)


def typo(t):
    """Small slips of the kind a speech model makes."""
    w = t.split()
    if len(w) > 3 and R.random() < 0.12:
        w.pop(R.randrange(len(w)))
    t = " ".join(w)
    if R.random() < 0.4:
        return speechy(t)  # how the speech model spells Hindi
    for a, b in (
        ("accha", "acha"),
        ("accha", "achha"),
        ("bahut", "bohot"),
        ("nahi", "nahin"),
        ("theek", "thik"),
        ("mein", "me"),
        ("mehnga", "mahanga"),
        ("bekaar", "bekar"),
        ("badhiya", "badiya"),
        ("kharab", "kharaab"),
        ("ganda", "gandha"),
        ("jagah", "jagha"),
    ):
        if R.random() < 0.25:
            t = t.replace(a, b)
    if R.random() < 0.06 and len(t) > 8:
        i = R.randrange(1, len(t) - 1)
        t = t[:i] + t[i + 1 :]
    return t


def spoken():
    r = R.random()
    a = [0] * 6
    if r < 0.06:
        return dict(t=norm(R.choice(P.NONE)), o=1, a=a, src="spoken")
    if r < 0.26:
        o = R.choice(["happy", "unhappy", "mixed"])
        t = R.choice(sp(P.OVERALL[o]))
        return dict(
            t=norm(typo(R.choice(P.PRE) + t + R.choice(P.POST))),
            o=["unhappy", "mixed", "happy"].index(o),
            a=a,
            src="spoken",
        )
    n = 1 if r < 0.62 else 2 if r < 0.95 else 3
    ks = R.sample(range(6), n)
    pol = [R.random() < 0.5 for _ in ks]
    if n > 1 and R.random() < 0.5:
        pol = [pol[0]] * n
    parts = []
    for i, (k, p) in enumerate(zip(ks, pol)):
        a[k] = 2 if p else 1
        if i:
            parts.append(R.choice(P.AND if pol[i - 1] == p else P.BUT))
        parts.append(fragment(ASPECTS[k], p))
    o = 2 if all(pol) else 0 if not any(pol) else 1
    if o != 1 and R.random() < 0.15:
        parts.append(R.choice(sp(P.OVERALL["happy" if o else "unhappy"])))
    return dict(t=norm(typo(R.choice(P.PRE) + " ".join(parts) + R.choice(P.POST))), o=o, a=a, src="spoken")


def hand():
    out = []
    for l in open(pathlib.Path(__file__).parent / "handwritten_test.tsv"):
        if l.startswith("#"):
            continue
        t, o, a = l.rstrip("\n").split("\t")
        v = {x[:-1]: 2 if x[-1] == "+" else 1 for x in a.split()}
        out.append(
            dict(t=norm(t), o=["unhappy", "mixed", "happy"].index(o), a=[v.get(k, 0) for k in ASPECTS], src="hand")
        )
    return out


hw = hand()
seen = {r["t"] for r in hw}
tests = mabsa("test") + indic("test") + hw
seen |= {r["t"] for r in tests}
# IndicSentiment ships test + a small validation part only: validation is used to train, test stays held out.
train = [
    r for r in mabsa("train") + indic("validation") + [spoken() for _ in range(10000)] if r["t"] and r["t"] not in seen
]
dev = [r for r in mabsa("dev") if r["t"] not in seen]
R.shuffle(train)
for n, rows in (("train", train), ("dev", dev), ("test", tests)):
    open(OUT / f"{n}.jsonl", "w").write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
    c = {}
    for r in rows:
        c[r["src"]] = c.get(r["src"], 0) + 1
    print(n, len(rows), c)
