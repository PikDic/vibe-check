"""Devanagari -> casual Roman Hindi ("Hinglish"), the way people type it and the way the
speech model writes it. Rule-based: good enough to make training text, not a linguistics tool."""

import re

C = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
        "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
    )
)
NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f", "य": "y"}
V = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",
    "ऍ": "e",
}
M = {
    "ा": "a",
    "ि": "i",
    "ी": "i",
    "ु": "u",
    "ू": "u",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॉ": "o",
    "ॅ": "e",
}
WORDS = {
    "है": "hai",
    "हैं": "hain",
    "नहीं": "nahi",
    "में": "mein",
    "मैं": "main",
    "और": "aur",
    "यह": "yeh",
    "ये": "ye",
    "वह": "woh",
    "वो": "wo",
    "बहुत": "bahut",
    "अच्छा": "accha",
    "अच्छी": "acchi",
    "अच्छे": "acche",
    "था": "tha",
    "थी": "thi",
    "थे": "the",
    "क्या": "kya",
    "क्यों": "kyun",
    "हम": "hum",
    "सब": "sab",
    "कुछ": "kuch",
    "लेकिन": "lekin",
    "सेवा": "service",
    "भोजन": "khana",
    "खाना": "khana",
    "स्टाफ": "staff",
    "कर्मचारी": "staff",
    "होटल": "hotel",
    "रेस्तरां": "restaurant",
    "रेस्टोरेंट": "restaurant",
    "कमरा": "room",
    "कमरे": "room",
    "स्वच्छ": "saaf",
    "साफ": "saaf",
    "कीमत": "price",
    "कीमतें": "prices",
    "स्थान": "jagah",
    "जगह": "jagah",
    "उत्कृष्ट": "excellent",
    "शानदार": "shandar",
    "हमने": "humne",
    "मैंने": "maine",
    "इसके": "iske",
    "बढ़िया": "badhiya",
    "गुणवत्ता": "quality",
    "वातावरण": "mahaul",
    "मूल्य": "price",
    "अत्यंत": "bahut",
    "स्वादिष्ट": "swadisht",
    "मैत्रीपूर्ण": "friendly",
    "यहाँ": "yahan",
    "यहां": "yahan",
    "वहाँ": "wahan",
    "वहां": "wahan",
    "एक": "ek",
    "को": "ko",
    "हो": "ho",
    "भी": "bhi",
    "ही": "hi",
    "की": "ki",
    "का": "ka",
    "के": "ke",
    "से": "se",
    "पर": "par",
    "तो": "to",
    "न": "na",
    "व": "aur",
}
VIR, NUK = "्", "़"


def read_units(w: str, long: bool) -> list:
    """Devanagari word -> [consonant, vowel or None when the inherent 'a' applies, nasal] for each letter."""
    u, i = [], 0
    while i < len(w):
        ch = w[i]
        if ch in C:
            cons = C[ch]
            if i + 1 < len(w) and w[i + 1] == NUK:
                cons = NUKTA.get(ch, cons)
                i += 1
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt == VIR:
                u.append([cons, "", ""])
                i += 1
            elif nxt in M:
                u.append([cons, "aa" if long and nxt == "ा" and i + 2 < len(w) else M[nxt], ""])
                i += 1
            else:
                u.append([cons, None, ""])
        elif ch in V:
            u.append(["", V[ch], ""])
        elif ch in "ंँ":
            if u:
                u[-1][2] = "n"
        elif ch in (VIR, NUK, "ः", "\u200c", "\u200d"):
            pass
        else:
            u.append(["", ch, ""])
        i += 1
    return u


def drop_silent_vowels(u: list, long: bool) -> None:
    """Hindi writes many short 'a's that nobody says."""
    n = len(u)
    if n > 1 and u[-1][1] is None and not u[-1][2]:
        u[-1][1] = ""  # final schwa is silent
    for k in range(n - 2, 0, -1):  # medial schwa: V C _ C V
        if not long and u[k][1] is None and not u[k][2] and u[k + 1][1] not in ("",) and u[k - 1][1] != "":
            u[k][1] = ""


def word(w: str, long: bool = False) -> str:
    """long=True writes vowels the way the speech model does: "khaana", "samajhaaya"."""
    if w in WORDS:
        return speechy(WORDS[w]) if long else WORDS[w]
    u = read_units(w, long)
    drop_silent_vowels(u, long)
    return "".join(c + ("a" if v is None else v) + nz for c, v, nz in u)


# Casual spelling -> the speech model's spelling, for words we wrote ourselves.
SPEECH = dict(
    p.split(":")
    for p in """nahi:nahin accha:achchha acchi:achchhi acche:achchhe kharab:kharaab saaf:saaph safai:saphai khana:khaana khane:khaane kuch:kuchh zyada:zyaada aaram:aaraam dhyan:dhyaan banaya:banaaya jawab:javaab intezaar:intazaar karaya:karaaya swaad:svaad
waisa:vaisa waisi:vaisi mahaul:maahaul bakwaas:bakavaas aaunga:aaoonga samjhaya:samajhaaya sikhate:sikhaate batayi:bataai badtameezi:badatameezi bulane:bulaane baithne:baithane rukna:rukana padhate:padhaate awaaz:aavaaz kapda:kapada kaccha:kachcha mehnga:mahanga barbaad:barabaad bataye:bataaye lootte:lootate suthra:suthara rakhte:rakhate badbu:badaboo
kachra:kachara choti:chhoti dhundhne:dhoondhane vyavhar:vyavahaar tareeka:tareeqa silai:silaai padhai:padhaai kaafi:kaaphi lajawab:laajavaab yahan:yahaan kahin:kaheen umeed:ummeed
theek:thik mazaa:maza aayi:aai gayi:gai
didi:deedi sawaalon:savaalon hume:hamen humne:hamne maine:mainne woh:vah wo:vo yeh:yah
liye:lie diye:die layak:laayak""".split()
)


def speechy(t: str) -> str:
    return " ".join(SPEECH.get(w, w) for w in t.split(" "))


def romanize(s: str, long: bool = False) -> str:
    s = s.replace("।", ".").translate({0x0966 + d: str(d) for d in range(10)})
    return re.sub(r"[\u0900-\u097F\u200c\u200d]+", lambda m: word(m.group(), long), s)


if __name__ == "__main__":
    for t in [
        "स्वच्छ और नया होटल",
        "लॉबस्टर बहुत बेस्वाद थे लेकिन दाम ठीक थे।",
        "कर्मचारियों का व्यवहार अच्छा नहीं था",
        "समय बर्बाद हुआ, इंतज़ार करना पड़ा",
    ]:
        print(romanize(t), "|", romanize(t, True))
