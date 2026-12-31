"""The 'untrained model' comparison: frozen encoder + logistic regression. Usage: probe.py ENCODER_DIR [N]"""

import json
import pathlib
import random
import sys
import time

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from transformers import AutoModel, AutoTokenizer

H = pathlib.Path(__file__).parent
torch.set_num_threads(4)


def embed(m, tok, T, pre=""):
    out = np.zeros((len(T), m.config.hidden_size), np.float32)
    idx = sorted(range(len(T)), key=lambda i: len(T[i]))
    with torch.no_grad():
        for k in range(0, len(T), 64):
            b = idx[k : k + 64]
            e = tok([pre + T[i] for i in b], padding=True, truncation=True, max_length=48, return_tensors="pt")
            e.pop("token_type_ids", None)
            h = m(**e).last_hidden_state
            a = e["attention_mask"].unsqueeze(-1)
            out[b] = ((h * a).sum(1) / a.sum(1)).numpy()
    return out


if __name__ == "__main__":
    d = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
    t0 = time.time()
    m = AutoModel.from_pretrained(d).eval()
    tok = AutoTokenizer.from_pretrained(d)
    pre = "query: " if "e5" in d else ""
    L = lambda x: [json.loads(l) for l in open(H / "data" / f"{x}.jsonl")]
    tr, dv = L("train")[:n], random.Random(1).sample(L("dev"), 900)
    X, Z = embed(m, tok, [r["t"] for r in tr], pre), embed(m, tok, [r["t"] for r in dv], pre)
    y = np.array([r["o"] for r in tr])
    k = y >= 0
    c = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=300)).fit(X[k], y[k])
    p = c.predict(Z)
    for s in sorted({r["src"] for r in dv}):
        print(d[-6:], s, round(np.mean([a == r["o"] for a, r in zip(p, dv) if r["src"] == s]), 3))
    print("seconds", round(time.time() - t0))
