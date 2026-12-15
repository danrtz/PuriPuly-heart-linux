from __future__ import annotations

import re
from collections.abc import Iterator

_DIGITS = "一二三四五六七八九"
_ONES = ("", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう")
_DAYS = "ついたち ふつか みっか よっか いつか むいか なのか ようか ここのか とおか".split()
_NUMBER = re.compile(
    r"(?<![〇零一二三四五六七八九十百千万億兆\d])([一二三四五六七八九十]{1,3}|[0-9０-９]{1,2})(週間|時間|分間|[月日時分人本匹歳])"
)
_COUNTRIES = {
    "日本",
    "外国",
    "中国",
    "韓国",
    "米国",
    "英国",
    "台湾",
    "アメリカ",
    "イギリス",
    "カナダ",
    "フランス",
    "ドイツ",
    "インド",
    "オーストラリア",
}
_VALUES = {}
for _n in range(1, 61):
    _tens, _ones = divmod(_n, 10)
    _VALUES[
        (_DIGITS[_tens - 1] if _tens > 1 else "")
        + ("十" if _tens else "")
        + (_DIGITS[_ones - 1] if _ones else "")
    ] = _n


def _counter(n: int, unit: str, after_month: bool) -> str | None:
    if n == 0:
        return {"時": "れいじ", "分": "れいふん", "人": "ぜろにん"}.get(unit)
    tens, last = divmod(n, 10)
    prefix = (_ONES[tens] if tens > 1 else "") + ("じゅう" if tens else "")
    number = prefix + _ONES[last]
    if unit == "月" and 1 <= n <= 12:
        return {4: "し", 7: "しち", 9: "く"}.get(n, number) + "がつ"
    if unit in {"時", "時間"} and n <= 24:
        return (
            prefix
            + {4: "よ", 7: "しち", 9: "く"}.get(last, _ONES[last])
            + ("じ" if unit == "時" else "じかん")
        )
    if unit == "日" and 1 <= n <= 31:
        if n == 1 and not after_month:
            return None
        if n <= 10:
            return _DAYS[n - 1]
        if n == 20:
            return "はつか"
        if last == 4:
            return prefix + "よっか"
        return prefix + {7: "しち", 9: "く"}.get(last, _ONES[last]) + "にち"
    if unit == "人":
        if n in (1, 2):
            return "ひとり" if n == 1 else "ふたり"
        return (prefix + "よ" if last == 4 else number) + "にん"
    if unit == "歳" and n == 20:
        return "はたち"
    if unit == "週間" and n == 1:
        return "いっしゅうかん"
    if unit in {"本", "匹", "分", "分間"}:
        contracted = last in (1, 6, 8) or (last == 0)
        if contracted:
            number = number[:-1] + "っ"
        if unit in {"分", "分間"}:
            return (
                number
                + ("ぷん" if contracted or last in (3, 4) else "ふん")
                + ("かん" if unit == "分間" else "")
            )
        endings = ("ほん", "ぼん", "ぽん") if unit == "本" else ("ひき", "びき", "ぴき")
        return number + endings[2 if contracted else 1 if last == 3 else 0]
    return None


def adjusted_tokens(
    text: str, tokens: list[tuple[int, str, str]]
) -> Iterator[tuple[int, str, str]]:
    boundaries = {start + len(base) for start, base, _ in tokens}
    numbers = {}
    for m in _NUMBER.finditer(text):
        raw, unit = m.groups()
        n = int(raw) if raw.isdecimal() else _VALUES.get(raw)
        if (unit == "分" and text.startswith("の", m.end())) or (
            unit == "歳" and text.startswith("代", m.end())
        ):
            continue
        if n is not None and n <= 60 and m.end() in boundaries:
            reading = _counter(n, unit, m.start() > 0 and text[m.start() - 1] == "月")
            if reading:
                numbers[m.start()] = (m[0], reading)
    end = 0
    previous = ""
    for i, (start, base, reading) in enumerate(tokens):
        if start < end:
            continue
        if start in numbers and not (
            (base == "十分" and reading == "じゅうぶん")
            or (base == "五月" and reading == "さつき")
            or text.startswith(("さん", "様", "君", "氏"), start + len(numbers[start][0]))
        ):
            base, reading = numbers[start]
        elif (
            base == "日本"
            and i + 1 < len(tokens)
            and tokens[i + 1][0] == start + 2
            and tokens[i + 1][1] in {"語", "人"}
        ):
            reading = "にほん"
        elif base == "人" and start == end and previous in _COUNTRIES:
            reading = "じん"
        elif base == "中" and text[max(0, start - 2) : start] == "一日" and previous == "日":
            reading = "じゅう"
        yield start, base, reading
        end = start + len(base)
        previous = base
