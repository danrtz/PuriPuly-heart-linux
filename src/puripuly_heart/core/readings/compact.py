import gzip
import json
import math
import zlib
from functools import lru_cache
from pathlib import Path

PAIRS = {
    "方": ("ほう", "かた"),
    "行": ("い", "おこな"),
    "川": ("かわ", "がわ"),
    "実": ("じつ", "み"),
    "空": ("そら", "から"),
}


def features(left: str, right: str):
    def kind(c):
        if "一" <= c <= "龯":
            return "K"
        if "ぁ" <= c <= "ゖ":
            return c
        if "ァ" <= c <= "ヺ":
            return "A"
        return "."

    a = "^" + left[-6:]
    b = right[:6] + "$"
    yield "_"
    for prefix, seq in (("L", a[::-1]), ("R", b)):
        kinds = "".join(map(kind, seq))
        for i in range(1, min(4, len(seq)) + 1):
            yield prefix + seq[:i]
            if kinds[:i] != seq[:i]:
                yield prefix + "#" + kinds[:i]
        for i, ch in enumerate(seq[1:6], 1):
            yield prefix + str(i) + ch
    yield "B" + a[-1] + b[0]
    yield "C" + kind(a[-1]) + kind(b[0])


@lru_cache(maxsize=1)
def models():
    path = Path(__file__).resolve().parents[2] / "data" / "ja_context.json.gz"
    try:
        with gzip.open(path, "rt", encoding="utf8") as stream:
            return json.load(stream)
    except OSError, EOFError, ValueError, zlib.error:
        return {}


def choose(text: str, start: int, base: str, reading: str) -> str:
    key = base[0]
    if key not in PAIRS or base != ("行っ" if key == "行" else key):
        return reading
    before, after = PAIRS[key]
    if reading != before + base[1:]:
        return reading
    model = models().get(key)
    if not model:
        return reading
    weights, out, scale = model
    h = [0] * len(out)
    for feature in features(text[max(0, start - 6) : start], text[start + 1 : start + 7]):
        row = weights.get(feature)
        if row:
            for i, x in enumerate(row):
                h[i] += x
    score = sum(w * math.tanh(v * scale) for w, v in zip(out, h))
    return after + base[1:] if score >= (1.0 if key == "方" else 2.0) else reading
