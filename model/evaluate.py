"""Scores the shipped model on held-out text, against a word list, TF-IDF, and the untrained base model.
Usage: python model/evaluate.py E5_DIR MODEL_DIR   -> prints a table and writes model/results.json"""

import json
import os
import pathlib
import random
import sys

import numpy as np

H = pathlib.Path(__file__).parent
os.environ["VIBE_MODEL"] = sys.argv[2]
os.environ["VIBE_THREADS"] = "4"
sys.path[:0] = [str(H.parent), str(H)]
from probe import embed
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from transformers import AutoModel, AutoTokenizer

from app import understand as U

L = lambda n: [json.loads(l) for l in open(H / "data" / f"{n}.jsonl")]
train = L("train")
R = random.Random(5)
byt = {}
for r in L("test"):
    byt.setdefault(r["src"], []).append(r)
test = {s: R.sample(v, min(500, len(v))) for s, v in byt.items()}
flat = [r for v in test.values() for r in v]


def heads(X, Z, n):
    y = np.array([[r["o"]] + r["a"] for r in train[:n]])
    out = []
    for j in range(7):
        k = y[:, j] >= 0
        out.append(
            LogisticRegression(C=1 if j < 0 else 0.3, max_iter=300, class_weight=None if j == 0 else "balanced")
            .fit(X[k], y[k, j])
            .predict(Z)
        )
    return np.stack(out, 1)


v = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, max_features=60000, sublinear_tf=True)
P = {}
P["tfidf"] = heads(v.fit_transform([r["t"] for r in train]), v.transform([r["t"] for r in flat]), len(train))
m = AutoModel.from_pretrained(sys.argv[1]).eval()
tok = AutoTokenizer.from_pretrained(sys.argv[1])
s = StandardScaler()
X = s.fit_transform(embed(m, tok, [r["t"] for r in train[:4000]], "query: "))
P["untrained"] = heads(X, s.transform(embed(m, tok, [r["t"] for r in flat], "query: ")), 4000)
code = lambda u: [U.MOODS.index(u["mood"])] + [{"bad": 1, "good": 2}.get(u["topics"].get(k), 0) for k in U.ASPECTS]
P["words"] = np.array([code(U.rules(r["t"])) for r in flat])
P["ours"] = np.array([code(U.understand(r["t"])) for r in flat])
res = {}


def f1(p, g, cols):
    tp = fp = fn = 0
    for j in cols:
        k = g[:, j] >= 0
        a, b = p[k, j], g[k, j]
        tp += ((a == b) & (b > 0)).sum()
        fp += ((a > 0) & (a != b)).sum()
        fn += ((b > 0) & (a != b)).sum()
    return round(float(2 * tp / max(1, 2 * tp + fp + fn)), 3), int(tp + fn)


i = 0
print(f"{'test set':16}{'n':>5}  " + "".join(f"{n + ' mood/topic':>22}" for n in P))
for s, rows in test.items():
    g = np.array([[r["o"]] + r["a"] for r in rows])
    row = {}
    for n, p in P.items():
        q = p[i : i + len(rows)]
        t = f1(q, g, range(1, 7))
        row[n] = dict(mood=round(float((q[:, 0] == g[:, 0]).mean()), 3), topics=t[0] if t[1] else None)
    i += len(rows)
    res[s] = dict(n=len(rows), **row)
    print(f"{s:16}{len(rows):5}  " + "".join(f"{str(x['mood']) + ' / ' + str(x['topics']):>22}" for x in row.values()))
hw = [k for k, r in enumerate(flat) if r["src"] == "hand"]
g = np.array([[r["o"]] + r["a"] for r in test["hand"]])
res["hand_by_topic"] = {k: dict(zip(("f1", "n"), f1(P["ours"][hw], g, [j + 1]))) for j, k in enumerate(U.ASPECTS)}
print(res["hand_by_topic"])
for k in hw:
    if P["ours"][k][0] != flat[k]["o"] or (P["ours"][k][1:] != flat[k]["a"]).any():
        print("  miss:", flat[k]["t"], "| want", flat[k]["o"], flat[k]["a"], "| got", P["ours"][k].tolist())
json.dump(res, open(H / "results.json", "w"), indent=1)
