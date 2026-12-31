"""Writes model/data/serious_{train,dev}.jsonl. Row: {t, o, a, s: kind 0..6, src}. Dev lines come from templates that are
never in train. Usage: python model/build_serious.py [TEST_FILE ...]  (lines close to anything quoted there are dropped)"""

import difflib
import json
import pathlib
import random
import re
import sys
import zlib

H = pathlib.Path(__file__).parent
sys.path[:0] = [str(H), str(H.parent)]
import serious_lines as S

from app.translit import romanize, speechy

R = random.Random(11)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'\u0900-\u097F]", " ", t.lower())).strip()


tests = {norm(l.split("\t")[0]) for l in open(H / "handwritten_test.tsv")}
for f in sys.argv[1:]:
    tests |= {
        norm(x)
        for x in re.findall(r"'([^'\n]{8,})'|\"([^\"\n]{8,})\"", open(f, encoding="utf-8").read())
        for x in x
        if x
    }
roman_tests = [norm(romanize(t)) for t in tests]


def close(t):
    t = norm(romanize(t))
    return any(
        difflib.SequenceMatcher(None, t, x).quick_ratio() > 0.75 and difflib.SequenceMatcher(None, t, x).ratio() > 0.75
        for x in roman_tests
    )


def fill(t):
    while "{" in t:
        t = re.sub(r"\{(\w+)\}", lambda m: R.choice(S.SLOTS[m.group(1)].split("|")), t)
    return t


def lines(text, kind, mood, copies):
    out = {"train": [], "dev": []}
    bank = [l for l in text.strip().split("\n") if l]
    for l in bank:
        part = "dev" if zlib.crc32(l.encode()) % 6 == 0 else "train"
        for _ in range((copies if "{" in l else copies // 2) if part == "train" else (4 if "{" in l else 1)):
            t, m = fill(l), mood
            if close(t):
                continue
            if part == "train":
                if re.search("[\u0900-\u097f]", t) and R.random() < 0.3:
                    t = romanize(t, R.random() < 0.5)
                if R.random() < 0.35:
                    t = speechy(t)
                if kind and R.random() < 0.3:
                    t += R.choice(S.SLOTS["tail"].split("|"))
                if R.random() < 0.12:  # a harmless clause around it, as people really talk
                    x = R.choice(
                        [
                            "khana accha tha lekin ",
                            "service theek thi par ",
                            "sab accha tha but ",
                            "jagah acchi hai par ",
                        ]
                    )
                    m, t = (1 if not kind else 0, x + t) if mood == 0 else (mood, t)
            out[part].append(dict(t=norm(t), o=m, a=[-1] * 6, s=kind, src="serious"))
    return out


sets = [lines(b, k, 0, 14) for k, b in S.BANK.items()] + [lines(S.SAFE_HAPPY, 0, 2, 16), lines(S.SAFE_BAD, 0, 0, 14)]
sets += [lines(S.EVERYDAY_HAPPY, 0, 2, 45), lines(S.EVERYDAY_BAD, 0, 0, 45)]
for part in ("train", "dev"):
    rows = list({r["t"]: r for x in sets for r in x[part]}.values())
    R.shuffle(rows)
    open(H / f"data/serious_{part}.jsonl", "w").write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
    print(part, len(rows), "serious", sum(r["s"] > 0 for r in rows))
