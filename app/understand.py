"""Transcript -> mood, topics, and whether it needs a person now."""

import os
import re
from functools import lru_cache
from pathlib import Path

from .translit import romanize

ASPECTS = ["staff", "wait", "quality", "price", "clean", "place"]
MOODS = ["unhappy", "mixed", "happy"]
DIR = Path(os.environ.get("VIBE_MODEL", Path(__file__).parent.parent / "models/reviews"))

KINDS = ["health", "danger", "violence or abuse", "theft or fraud", "pests or things in food", "asked for the manager"]
SERIOUS_AT, HARMLESS = 0.4, 0.05  # chosen on model/data/serious_dev.jsonl and the happy dev reviews

# The word list backs up the model: it tells the owner the exact words. Matched on squash()ed text,
# so one spelling covers "badtameezi"/"badatameeji", and Devanagari is romanised first.
SERIOUS = {
    "health": r"alerg\w*|rashe?s?|infection\w*|inphection|blood|blid\w*|khun|burn(t|ed)?|jal ga[iy]\w*|jala d\w+|injur\w+|chot lag\w*|hospital|aspatal|food poison\w*|"
    r"vomit\w*|ulti(yan?|yon)? (ho|hu|a|kar|lag)\w*|ulti(yan?|yon)? (band )?nahin? (ruk|band)\w*|ultiyan|sick|bimar\w*|tabiyat kharab|pet (kharab|dard|me dard|mein dard)|chakar a\w*|behosh\w*|faint\w*|slipped|slip ho\w*|phisal\w*|fisal\w*|gir ga\w+|gira|fell down|i fell|fracture\w*|(galat|wrong|expired?|purani) (dawa\w*|dava\w*|medicine\w*|injection\w*|tablet\w*|goli)|(needle|sui|sui[ny]a|syringe|razor|ustara|blade) (was |were |thi |the |tha )?(not clean|dirty|gand\w+|used|purani|saf nahin?)|(dirty|used|gandi|purani) (needle|sui|syringe|blade|razor)|(kil|pin|nail|plastic|blade|stone|pathar|kankar|wire|taar) (tha |thi |nikla |nikli |mila |mili )?(khane|food|khana)( mein| me)?|(nail|plastic|blade|stone|wire|glass|metal) in (the |my )?(food|khana|roti|rice|biryani)|"
    r"expired|expire (ho|hu|tha|thi|the|wal|mal|saman|product|dudh|milk)\w*|eksapay(a?r|a?rd|ard)( ho\w*)?|(past|after|crosed|beyond) (the |its |their )?(expir\w+|best before|sel by|use by)|"
    r"(expir\w+|eksapaya?ri|best before)( date| det)? (is |was |had |has )?(already )?(nikal|nikl|khatam|gone|over|pas|cros|par ho|ja chuk|ho chuk|ho ga)\w*|"
    r"unconscious|(?<!by )accident\w*|aksident\w*|electric shock|shock lag\w*|current lag\w*|(glas|kanch|shishe) ka tukda\w*|glas in|(piece|pieces) of glas|galat (operation|ilaj)",
    "danger": r"(gas|gais) (is |was |ki |ka )?(leak|lik|smel|badbu|badabu)\w*|smel of gas|aag lag (ga|gy|rah|ja)\w*|aag lagi|(on|caught|catch) fire|fire in|there was a fire|"
    r"short circuit|sparking|(cylinder|silendar|silindar) (phat|fat|blast|burst)\w*|(dog|cat|monkey|snake|rat) (bit|biten|has biten|bite (me|my|us|kiya|kar))|biten by|"
    r"(kute|kuta|bili|bandar|sanp|chuhe) (ne|nai) (mujhe |muje |bache ko |use )?kat\w*|sanp",
    "violence or abuse": r"tha?pad\w*|mara pita|marpit|mar pit|pitai|hath uthaya|dhaka (diya|mara)|slap\w*|hit me|beat me|punched|punch mar\w*|dhamki\w*|threat\w*|gali(yan|yon)? (d|bak)\w+|"
    r"abus\w*|haras\w*|molest\w*|touched me|uncomfortable|stared|staring|ghur (raha|rahe)|ghurta|ghurte|gandi nazar\w*|galat nazar\w*|creepy|shouted|shouting|yel(ed|ing) at|screamed at|chilaya|chilaye|chilane lag\w*|chh?ed(a|i|te|ti|ne|na| ?khani|chad)?|galat (tarike?|tarah|jagah) (se |par |pe )?(mujhe )?chh?u\w*|badtamizi|badatamizi",
    "theft or fraud": r"chori|chura\w*|chor|stole\w*|stolen|theft|fraud\w*|froad|cheat\w*|dhokha\w*|scam\w*|police|pulis|court|refund\w*|riphand|pais[ea] (wapas|vapas|wapis|vapis)\w*|rashi (ko )?(wapas|vapas)",
    "pests": r"co[ck]+roach\w*|kokroch|lizard\w*|chhipkali\w*|chipkali\w*|rats?|chuh[ae]\w*|kid[ae]|worms?|ins[ei]cts?",
    "asked for the manager": r"complain\w*|sh?ikayat (kar|darj|likh)\w*|manager",
}


def one_spelling(t):
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("chchh", "chh")):
        t = t.replace(a, b)
    return re.sub(r"([b-df-hj-np-tv-z])\1", r"\1", t)


SERIOUS = {k: re.compile(rf"\b({one_spelling(v)})\b") for k, v in SERIOUS.items()}
# One more word may stand between, but only a harmless one: "no food poisoning", not "no gloves blood everywhere".
BEFORE = re.compile(
    r"\b(no|anti|bina|without|zero|nothing|not a single|never( got| get| been| had| felt)?)"
    r"\s+((any|more|single|such|a|the|bad|skin|food|even|once|got|get|getting) )?$"
)
AFTER = re.compile(r"\s+(friendly|fri|free|safe)\b")
# "allergy nahi hui": it did not happen. "khoon nahi ruka", "cockroach nahi hataya", "refund nahi diya": it did.
NOT_HERE = re.compile(
    r"\s+(nahin?|nai)(\s+(hui?|hue|hua|hai|hain|ho|hota|hoti|hote|tha|thi|the|mila|mili|mile|dikha|dikhi|dikhe|dikhta|dikhte|"
    r"aya|ayi|aye|ata|ati|ate|nikla|nikli|nikle|lagi|laga)\b|\s*$)"
)
# "expired": food as well as medicine, but not a coupon. "kabhi expired saman nahi mila" is praise, "expired saman wapas nahi liya" is not.
EXPIRED = re.compile(r"\b(expir|eksapa|best before|sel by|use by)")
# Only right beside it: "my coupon had expired", not "card se pay kiya, expired milk de diya". When in doubt it alerts.
PAPER = one_spelling(
    r"(coupon|kupan|offer|voucher|membership|subscription|plan|package|link|code|otp|card|warranty|licen[cs]e|token|insurance)s?"
)
PAPER_BEFORE = re.compile(rf"\b{PAPER} ((had|has|have|was|is|already|date|ka|ki|validity) ){{0,2}}$")
PAPER_AFTER = re.compile(rf"\s+{PAPER}\b")
MEDICINE = re.compile(r"dawa|dava|medicine|injection|tablet|goli")
NONE_FOUND = re.compile(
    r"\s+(\w+ ){0,2}(nahin?|nai|never) (mila|mili|mile|milta|milti|milte|dete|deta|diya|rakhte|rakhta|bechte|hota|hoti|hote|dekha|nikla|nikli)\b"
)
CRIME = re.compile(r"chor|fraud|dhok|scam|cheat|stol|thef")  # "chori nahi hui", unlike "refund nahi hua"
KOI = re.compile(r"\bkoi\s+$")  # "koi fraud nahi hua" is fine, "koi kida tha" is not
KIND_MANAGER = re.compile(r"manager (was|is|bahut|bahot|ne (achh?e|pyar|help))")
NIGHT = re.compile(r"\s+(ko|ke|ka|ki|mein|me|bhar|tak|se|din)\b")  # raat typed as "rat"


def squash(t):
    """One spelling per sound: aa/a, ee/i, oo/u, z/j-like doubles, chch/ch."""
    return one_spelling(norm(romanize(t)))


def words(text, mood=None):
    """The word list's reason this needs a person now, or None. Works on unclear words too: a false alarm costs one listen."""
    t = squash(text)
    long = norm(romanize(text, True)).split()
    said = norm(text).split()
    for why, rx in SERIOUS.items():
        for m in rx.finditer(t):
            i, n, after = t[: m.start()].count(" "), m.group(0).count(" ") + 1, t[m.end() :]
            if (
                (BEFORE.search(t[: m.start()]) and not m.group(0).startswith("refund"))
                or AFTER.match(after)
                or KIND_MANAGER.match(t[m.start() :])
            ):
                continue
            if (
                why in ("health", "pests", "danger") or CRIME.match(m.group(0)) or KOI.search(t[: m.start()])
            ) and NOT_HERE.match(after):
                continue
            paper = PAPER_BEFORE.search(t[: m.start()]) or PAPER_AFTER.match(after)
            if (
                EXPIRED.search(m.group(0))
                and not MEDICINE.search(m.group(0) + after[:12])
                and (paper or NONE_FOUND.match(after))
            ):
                continue
            if m.group(0) == "rat" and (long[i] != "rat" or NIGHT.match(after)):
                continue  # squash() makes raat (night) look like rat
            if mood == "happy" and why == "asked for the manager":
                continue
            return f"{why}: {' '.join(said[i : i + n])}"  # squash() keeps the word count
    return None


def norm(t):
    t = re.sub(r"[^\w\s'\u0900-\u097F]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(1)
def _load():
    if not (DIR / "model.onnx").exists():
        return None
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(DIR / "tokenizer.json"))
    tok.enable_truncation(48)
    o = ort.SessionOptions()
    o.intra_op_num_threads = int(os.environ.get("VIBE_THREADS", "2"))
    return tok, ort.InferenceSession(str(DIR / "model.onnx"), o, providers=["CPUExecutionProvider"])


POS = re.compile(
    r"\b(a+c+h+a|achh?[aie]|mast|badhiya|best|good|great|love[d]?|nice|perfect|happy|khush|excellent|amazing|vasool|helpful|clean|saaf|अच्छा|अच्छे|बढ़िया)\b",
    re.I,
)
NEG = re.compile(
    r"\b(nahi+n?|not|bad|bek+a+r|kharab|gand[aie]|dirty|rude|slow|late|worst|mehng[aie]|expensive|ghatiya|bakwaas|wait|never|poor|गंदा|नहीं|खराब|महंगा)\b",
    re.I,
)
KEYS = {
    "staff": r"staff|doctor|waiter|trainer|receptionist|behaviour|rude|helpful|स्टाफ",
    "wait": r"wait\w*|late|slow|quick|fast|der|line|queue|ghant[ae]|इंतज़ार|देर",
    "quality": r"khana|food|haircut|baal|kaam|quality|taste|repair|service|खाना|बाल",
    "price": r"price|paise|paisa|mehng\w*|sasta|bill|expensive|rate|daam|charge\w*|महंगा",
    "clean": r"clean|saaf|gand\w*|dirty|safai|hygien\w*|smell\w*|गंदा|साफ",
    "place": r"parking|ac|jagah|place|seat\w*|ambience|mahaul|music|location",
}


def rules(text):
    """Keyword baseline, only for model/evaluate.py. The app never uses it."""
    t = norm(text)
    p, n = len(POS.findall(t)), len(NEG.findall(t))
    mood = 2 if p > n else 0 if n > p else 1
    s = {2: "good", 0: "bad"}.get(mood) or ("bad" if n else "good")
    return {"mood": MOODS[mood], "sure": 0.5, "topics": {k: s for k in ASPECTS if re.search(rf"\b({KEYS[k]})\b", t)}}


def predict(texts):
    """Per text: mood and topics (7 x 3), and the kind of serious complaint (none first, then KINDS)."""
    tok, sess = _load()
    import numpy as np

    pad = tok.token_to_id("<pad>")
    enc = [tok.encode("query: " + norm(t)) for t in texts]
    w = max(len(e.ids) for e in enc)
    ids = np.array([e.ids + [pad] * (w - len(e.ids)) for e in enc], dtype=np.int64)
    out = sess.run(
        None,
        {
            "input_ids": ids,
            "attention_mask": np.array([[1] * len(e.ids) + [0] * (w - len(e.ids)) for e in enc], dtype=np.int64),
        },
    )
    return [(e := np.exp(z - z.max(-1, keepdims=True))) / e.sum(-1, keepdims=True) for z in out]


NOT = re.compile(r"\b(nahin?|nai|not|never)\b")  # "cockroach nahi hataya": the model misses these, so the word stands


def serious(text, mood, kinds):
    """Why this needs a person now, or None. The model decides; the word list adds what it missed and gives exact words.
    A word is overruled only when the model is sure it is harmless and the customer is happy: "gir gaya price"."""
    p, w = 1 - float(kinds[0]), words(text, mood)
    said = squash(text)
    stands = NOT.search(said) or EXPIRED.search(said)
    if w and not (mood == "happy" and p < HARMLESS and not stands):
        if mood == "happy" and p < SERIOUS_AT and not NOT.search(said):
            why, word = w.split(": ", 1)
            return f"maybe {why}, they said “{word}”"
        return w
    if p >= SERIOUS_AT:
        return f"maybe {KINDS[int(kinds[1:].argmax())]}"
    return None


def understand(text):
    if not norm(text):
        return {"mood": None, "sure": 0.0, "topics": {}, "serious": None, "by": "none"}
    if _load() is None:
        return {
            "mood": None,
            "sure": 0.0,
            "topics": {},
            "serious": words(text),
            "by": "none",
        }  # no model: say so, never guess
    else:
        # Typed messages and WhatsApp notes can be longer than the model reads at once.
        w = norm(text).split()
        parts = [" ".join(w[i : i + 25]) for i in range(0, len(w), 25)] if len(w) > 30 else [text]
        scores, kinds = predict(parts)
        p = scores.mean(0)
        m = int(p[0].argmax())
        r = {
            "mood": MOODS[m],
            "sure": round(float(p[0][m]), 3),
            "topics": {k: ["", "bad", "good"][int(q.argmax())] for k, q in zip(ASPECTS, p[1:]) if q.argmax()},
        }
        by = "model"
    r["serious"] = serious(text, r["mood"], kinds[kinds[:, 0].argmin()])
    r["by"] = by
    return r
