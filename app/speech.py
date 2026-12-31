"""Speech to text. One function, so the shared Indian-accent model can be swapped in with VIBE_ASR."""

import os
from functools import lru_cache
from pathlib import Path

MODEL = os.environ.get("VIBE_ASR", str(Path(__file__).parent.parent / "models/asr"))
MAX_SECONDS = 6.0  # the page stops at 5; the server does not trust the page
RATE = 16000
LANG = (
    os.environ.get("VIBE_ASR_LANG", "en") or None
)  # the Hinglish models write Hindi in Roman letters under "en"; set empty for plain Whisper


class BadAudio(Exception):
    pass


@lru_cache(1)
def _model():
    from faster_whisper import WhisperModel

    return WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("VIBE_THREADS", "2")))


def decode(path, seconds=MAX_SECONDS):
    """The first seconds as 16 kHz mono. Our own decoder: faster-whisper's breaks with recent PyAV releases."""
    import av
    import numpy as np

    parts, n, limit = [], 0, int(seconds * RATE)
    try:
        with av.open(str(path)) as box:
            if not box.streams.audio:
                raise BadAudio("no sound track")
            rs = av.AudioResampler(format="s16", layout="mono", rate=RATE)
            for frame in box.decode(audio=0):
                for f in rs.resample(frame):
                    x = f.to_ndarray().reshape(-1)
                    parts.append(x)
                    n += len(x)
                if n >= limit:
                    break
            else:
                for f in rs.resample(None):
                    parts.append(f.to_ndarray().reshape(-1))
    except av.FFmpegError as e:  # only a broken file; any other error is our bug and is logged
        raise BadAudio(str(e)) from e
    return (np.concatenate(parts) if parts else np.zeros(0, np.int16))[:limit].astype(np.float32) / 32768


def outline(audio, n=28):
    """Loudness around the clip as n digits, 0 to 9. Draws the review's character; cannot be turned back into speech."""
    import numpy as np

    if len(audio) < n:
        return ""
    v = np.array([np.sqrt((x**2).mean()) for x in np.array_split(audio, n)]) ** 0.6
    return "".join(str(int(round(9 * x / (v.max() or 1)))) for x in v)


def transcribe(path, limit=MAX_SECONDS):
    """-> {'text': str, 'confidence': 0..1, 'seconds': float}. Empty text means nobody spoke."""
    import math

    audio = decode(path, limit)
    if len(audio) < RATE * 0.3:
        return {"text": "", "confidence": 0.0, "seconds": len(audio) / RATE, "shape": ""}
    segs, _ = _model().transcribe(
        audio,
        language=LANG,
        task="transcribe",
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400, "speech_pad_ms": 200},
        condition_on_previous_text=False,
        no_repeat_ngram_size=4,
        max_new_tokens=int(64 * max(1, limit / MAX_SECONDS)),
    )
    segs = list(segs)
    text = " ".join(s.text.strip() for s in segs).strip()
    conf = math.exp(sum(s.avg_logprob for s in segs) / len(segs)) if segs else 0.0
    return {"text": text, "confidence": round(conf, 3), "seconds": len(audio) / RATE, "shape": outline(audio)}
