"""Adds the serious-complaint output to a trained checkpoint, keeping mood and topics in training so they do not drift.
Usage: python model/train_serious.py CHECKPOINT_DIR OUT_DIR [EPOCHS]   (run build_data.py and build_serious.py first)"""

import json
import math
import pathlib
import random
import re
import shutil
import sys
import time

import torch
import torch.nn as nn

H = pathlib.Path(__file__).parent
sys.path[:0] = [str(H), str(H.parent)]
from train import Vibe, load, predict, tokenizer
from transformers import AutoConfig, AutoModel

from app.understand import words

# Unhappy lines that may well be serious but carry no such label: leave them out of that output's training.
MAYBE = re.compile(
    r"twice|do baar|refund|cut me|dawai|medicine|sick|kaa?nch|uncomfortable|ghoor|gir ga|baal tha|hair in|khane mein|in my food|nikla|makkh|shouting|"
    r"dent|galat|extra|overcharg|dard|pain|jal|chor|loot|darr|unsafe|danger"
)


def checkpoint(d):
    c = json.loads((d / "config.json").read_text())
    m = Vibe(AutoModel.from_config(AutoConfig.for_model(c.pop("model_type"), **c), add_pooling_layer=False))
    print(m.load_state_dict(torch.load(d / "model.pt", weights_only=True), strict=False))
    m.bert.embeddings.word_embeddings.weight.requires_grad = False
    return m


def kind(model, tok, texts):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), 64):
            e = tok.encode_batch(["query: " + t for t in texts[i : i + 64]])
            z = model(torch.tensor([x.ids for x in e]), torch.tensor([x.attention_mask for x in e]))[1]
            out += z.softmax(-1).tolist()
    return out


if __name__ == "__main__":
    src, out = map(pathlib.Path, sys.argv[1:3])
    epochs = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    out.mkdir(parents=True, exist_ok=True)
    for f in ("tokenizer.json", "config.json"):
        shutil.copy(src / f, out)
    torch.manual_seed(3)
    random.seed(3)
    torch.set_num_threads(4)
    model, tok = checkpoint(src), tokenizer(out)
    rows = load("train")
    for r in rows:
        r["s"] = -1 if words(r["t"]) or (r["o"] == 0 and MAYBE.search(r["t"])) else 0
    rows += 2 * load("serious_train")
    if (H / "real/train.jsonl").exists():  # python model/build_real.py
        rows += [json.loads(l) for l in open(H / "real/train.jsonl")]
    bs, n, t0, run = 32, 0, time.time(), 0.0
    steps = epochs * math.ceil(len(rows) / bs)
    new = list(model.serious.parameters())
    old = [p for k, p in model.named_parameters() if p.requires_grad and not k.startswith("serious")]
    opt = torch.optim.AdamW([{"params": old, "lr": 3e-5}, {"params": new, "lr": 1e-3}], weight_decay=0.01)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / (steps * 0.05), (steps - s) / (steps * 0.95)))
    ce = nn.CrossEntropyLoss(ignore_index=-1, label_smoothing=0.05)
    topics = nn.CrossEntropyLoss(ignore_index=-1, weight=torch.tensor([1.0, 2.0, 2.0]))
    for ep in range(epochs):
        model.train()
        random.shuffle(rows)
        chunks = [sorted(rows[i : i + bs * 40], key=lambda r: len(r["t"])) for i in range(0, len(rows), bs * 40)]
        todo = [c[i : i + bs] for c in chunks for i in range(0, len(c), bs)]
        random.shuffle(todo)
        for b in todo:
            e = tok.encode_batch(["query: " + r["t"] for r in b])
            z, s = model(torch.tensor([x.ids for x in e]), torch.tensor([x.attention_mask for x in e]))
            y = torch.tensor([[r["o"]] + r["a"] for r in b])
            k = torch.tensor([r["s"] for r in b])
            loss = ce(z[:, 0], y[:, 0])
            if (y[:, 1:] >= 0).any():
                loss = loss + 2 * topics(z[:, 1:].reshape(-1, 3), y[:, 1:].reshape(-1))
            if (k >= 0).any():
                loss = loss + ce(s, k)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sch.step()
            opt.zero_grad()
            n, run = n + 1, run + loss.item()
            if n % 50 == 0:
                print(f"step {n}/{steps} loss {run / 50:.3f} {(time.time() - t0) / n:.2f}s/step", flush=True)
                run = 0.0
        torch.save(model.state_dict(), out / "model.pt")
        dev, sd = load("dev"), load("serious_dev")
        p = [1 - x[0] for x in kind(model, tok, [r["t"] for r in sd])]
        h = [1 - x[0] for x in kind(model, tok, [r["t"] for r in dev if r["o"] == 2])]
        mood = [x[0].index(max(x[0])) for x in predict(model, tok, dev)]
        print("epoch", ep, "mood", sum(a == r["o"] for a, r in zip(mood, dev)) / len(dev))
        for cut in (0.3, 0.5, 0.7):
            hit = [x > cut for x in p]
            print(
                f"  cut {cut}: caught {sum(a for a, r in zip(hit, sd) if r['s'])}/{sum(r['s'] > 0 for r in sd)},",
                f"look-alikes flagged {sum(a for a, r in zip(hit, sd) if not r['s'])}/{sum(r['s'] == 0 for r in sd)},",
                f"happy reviews flagged {sum(x > cut for x in h)}/{len(h)}",
                flush=True,
            )
