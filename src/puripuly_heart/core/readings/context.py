import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=3)
def corrections(language: str) -> dict:
    path = Path(__file__).resolve().parents[2] / "data" / f"readings_{language}.json"
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return table if isinstance(table, dict) else {}


def polyphone(text: str, index: int, reading: str) -> str:
    table = corrections("zh")
    ch = text[index]
    if table.get("=" + ch) != reading:
        return reading
    left = table.get(text[index - 1] + "|" + ch) if index else None
    right = table.get(ch + "|" + text[index + 1 : index + 2] + "|")
    if left and right and left != right:
        return reading
    return left or right or table.get(ch, reading)
