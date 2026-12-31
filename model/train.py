"""Fine-tunes intfloat/multilingual-e5-small (MIT) for spoken reviews: one overall head, six aspect heads.
Usage: python model/train.py E5_DIR OUT_DIR [--epochs 3] [--limit N]"""

import argparse
import json
import math
import pathlib
import random
import time

import torch
import torch.nn as nn
from tokenizers import Tokenizer
from transformers import AutoModel

H = pathlib.Path(__file__).parent


def trim_vocab(src, out):
    """The base model knows 100 languages; keep Latin and Devanagari pieces only. Shrinks it for small servers."""
    out.mkdir(parents=True, exist_ok=True)
    tj = json.loads((src / "tokenizer.json").read_text(encoding="utf-8"))
    vocab = tj["model"]["vocab"]
    special = {t["content"] for t in tj["added_tokens"]}
    ok = lambda t: all(ord(c) < 128 or c == "\u2581" or 0x900 <= ord(c) <= 0x97F for c in t)
    keep = [i for i, (t, _) in enumerate(vocab) if t in special or ok(t)]
    new = {vocab[i][0]: k for k, i in enumerate(keep)}
    tj["model"]["vocab"] = [vocab[i] for i in keep]
    tj["model"]["unk_id"] = new["<unk>"]
    for t in tj["added_tokens"]:
        t["id"] = new[t["content"]]
    for t in tj["post_processor"].get("special_tokens", {}).values():
        t["ids"] = [new[x] for x in t["tokens"]]
    tj["truncation"] = tj["padding"] = None
    (out / "tokenizer.json").write_text(json.dumps(tj, ensure_ascii=False), encoding="utf-8")
    m = AutoModel.from_pretrained(src, add_pooling_layer=False)
    w = m.embeddings.word_embeddings.weight.data[keep].clone()
    m.embeddings.word_embeddings = nn.Embedding.from_pretrained(w, freeze=True, padding_idx=new["<pad>"])
    m.config.vocab_size = len(keep)
    print("vocab", len(vocab), "->", len(keep), flush=True)
    return m


def tokenizer(d):
    t = Tokenizer.from_file(str(d / "tokenizer.json"))
    t.enable_truncation(48)
    t.enable_padding(pad_id=t.token_to_id("<pad>"), pad_token="<pad>")
    return t


class Vibe(nn.Module):
    def __init__(self, bert):
        super().__init__()
        self.bert = bert
        self.drop = nn.Dropout(0.1)
        self.head = nn.Linear(bert.config.hidden_size, 21)
        self.serious = nn.Linear(bert.config.hidden_size, 7)  # serious_lines.KINDS, trained by train_serious.py

    def forward(self, input_ids, attention_mask):
        h = self.bert(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        m = attention_mask.unsqueeze(-1).to(h.dtype)
        h = self.drop((h * m).sum(1) / m.sum(1))
        return self.head(h).view(-1, 7, 3), self.serious(h)  # mood and six topics; kind of serious complaint


def load(n):
    return [json.loads(l) for l in open(H / "data" / f"{n}.jsonl")]


def batches(rows, tok, bs, shuffle):
    idx = list(range(len(rows)))
    if shuffle:
        random.shuffle(idx)
        idx = [
            i
            for k in range(0, len(idx), bs * 40)
            for i in sorted(idx[k : k + bs * 40], key=lambda i: len(rows[i]["t"]))
        ]
    else:
        idx.sort(key=lambda i: len(rows[i]["t"]))
    out = [idx[k : k + bs] for k in range(0, len(idx), bs)]
    if shuffle:
        random.shuffle(out)
    for b in out:
        e = tok.encode_batch(["query: " + rows[i]["t"] for i in b])  # the base model expects this prefix
        yield (
            b,
            torch.tensor([x.ids for x in e]),
            torch.tensor([x.attention_mask for x in e]),
            torch.tensor([[rows[i]["o"]] + rows[i]["a"] for i in b]),
        )


def predict(model, tok, rows, bs=64):
    model.eval()
    out = [None] * len(rows)
    with torch.no_grad():
        for b, x, m, _ in batches(rows, tok, bs, False):
            for i, p in zip(b, model(x, m)[0].softmax(-1)):
                out[i] = p.tolist()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    torch.manual_seed(7)
    random.seed(7)
    torch.set_num_threads(4)
    out = pathlib.Path(a.out)
    model = Vibe(trim_vocab(pathlib.Path(a.src), out))
    tok = tokenizer(out)
    rows = load("train")[: a.limit]
    bs = 32
    steps = a.epochs * math.ceil(len(rows) / bs)
    opt = torch.optim.AdamW(
        [
            {"params": [p for p in model.bert.parameters() if p.requires_grad], "lr": 6e-5},
            {"params": model.head.parameters(), "lr": 1e-3},
        ],
        weight_decay=0.01,
    )
    sch = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min((s + 1) / (steps * 0.08), max(0, (steps - s) / (steps * 0.92)))
    )
    lo = nn.CrossEntropyLoss(ignore_index=-1, label_smoothing=0.05)
    la = nn.CrossEntropyLoss(ignore_index=-1, weight=torch.tensor([1.0, 2.0, 2.0]))
    n, t0, run = 0, time.time(), 0.0
    for ep in range(a.epochs):
        model.train()
        for _, x, m, y in batches(rows, tok, bs, True):
            z = model(x, m)[0]
            loss = 0.0
            if (y[:, 0] >= 0).any():
                loss = loss + lo(z[:, 0], y[:, 0])
            if (y[:, 1:] >= 0).any():
                loss = loss + 2 * la(z[:, 1:].reshape(-1, 3), y[:, 1:].reshape(-1))
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sch.step()
            opt.zero_grad()
            n += 1
            run += loss.item()
            if n % 50 == 0:
                print(f"ep {ep} step {n}/{steps} loss {run / 50:.3f} {(time.time() - t0) / n:.2f}s/step", flush=True)
                run = 0.0
        torch.save(model.state_dict(), out / "model.pt")
        (out / "config.json").write_text(json.dumps(model.bert.config.to_dict()))
        dev = load("dev")
        pr = predict(model, tok, dev)
        print(
            "epoch",
            ep,
            "dev overall acc",
            sum(p[0].index(max(p[0])) == r["o"] for p, r in zip(pr, dev)) / len(dev),
            flush=True,
        )
