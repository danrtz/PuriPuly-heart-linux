"""Build sparse reading corrections from the sources described in docs/Furigana.md."""

import json
import re
import struct
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import fugashi
import unidic_lite
from pypinyin import Style, lazy_pinyin
from pypinyin.contrib.tone_convert import to_tone


def titles(path):
    excluded = set(
        re.findall(r"ファイル名: (\S+)\s+行番号: (\d+)", path.with_name("errata.txt").read_text())
    )
    data = path.read_bytes()
    offset = 0
    while data[offset : offset + 4] == b"PK\x03\x04":
        size, _, name, extra = struct.unpack_from("<IIHH", data, offset + 18)
        member = Path(data[offset + 30 : offset + 30 + name].decode()).name
        start = offset + 30 + name + extra
        offset = start + size
        if size and offset <= len(data):
            skip = True
            for line in zlib.decompress(data[start:offset], -15).decode().splitlines():
                if line.startswith("行番号: "):
                    skip = (member, line.split()[1]) in excluded
                    yield ""
                elif not skip:
                    yield line


def japanese(root):
    counts = defaultdict(Counter)
    prev = last = ""
    for line in titles(root / "shosi.part"):
        if line.endswith("分かち書き"):
            continue
        cols = line.split("\t")
        if (
            len(cols) != 3
            or cols[2] != "漢字"
            or not re.fullmatch("[一-龯]{1,5}", cols[0])
            or not re.fullmatch("[ぁ-ゖー]+", cols[1])
        ):
            prev = ""
            continue
        word, r, _ = cols
        if prev:
            counts[prev + word][last + r] += 1
        if len(word) > 1:
            counts[word][r] += 1
        prev, last = word, r
    tagger = fugashi.Tagger(f'-d "{unidic_lite.DICDIR}"')
    kana = str.maketrans({i: i - 96 for i in range(0x30A1, 0x30F7)})
    result = {}
    for word, hist in counts.items():
        gold, n = hist.most_common(1)[0]
        if n < 6 or n / hist.total() < 0.98 or re.search("[一二三四五六七八九十]", word):
            continue
        parts = list(tagger(word))
        if len(parts) != 2 or any(not t.feature.kana for t in parts):
            continue
        a, b = parts
        x, y = (t.feature.kana.translate(kana) for t in parts)
        if gold != x + y and gold.startswith(x) and len(gold) > len(x):
            result[f"{a.surface}|{b.surface}|{y}"] = gold[len(x) :]
    return result


def mandarin(root):
    counts = defaultdict(Counter)
    with (root / "train.sent").open() as lines, (root / "train.lb").open() as labels:
        for line, label in zip(lines, labels, strict=True):
            left, t, r = line.strip().split("▁")
            if t in "一不个得地":
                continue
            y = to_tone(label.strip().replace("u:", "v"))
            for key in (t, left[-1:] + "|" + t, t + "|" + r[:1] + "|"):
                counts[key][y] += 1
    result = {}
    for key, hist in counts.items():
        y, n = hist.most_common(1)[0]
        confident = (
            n >= 100 and n / hist.total() >= 0.95 if len(key) == 1 else n >= 3 and n == hist.total()
        )
        if confident:
            result[key] = y
    model = {}
    for key, y in result.items():
        target = key.split("|")[1] if key.count("|") == 1 else key[0]
        default = lazy_pinyin(target, style=Style.TONE, v_to_u=True)[0]
        if y != default or result.get(target, y) != y:
            model[key] = y
            model["=" + target] = default
    return model


def korean(root):
    votes = defaultdict(set)
    for line in (root / "korean.jsonl").open():
        entry = json.loads(line)
        word = entry["word"]
        if not re.fullmatch("[가-힣]{2,8}", word):
            continue
        for sound in entry.get("sounds", []):
            pron = sound.get("hangeul", "")
            if len(pron) != len(word) or not re.fullmatch("[가-힣]+", pron):
                continue
            positions = []
            for i in range(1, len(word)):
                coda = (ord(word[i - 1]) - 44032) % 28
                onset, vowel = divmod((ord(word[i]) - 44032) // 28, 21)
                if (
                    coda
                    and not (coda == 4 and word[i] == "율")
                    and (ord(pron[i - 1]) - 44032) % 28
                    and onset == 11
                    and vowel in (2, 6, 12, 17, 20)
                    and (ord(pron[i]) - 44032) // 588 == (5 if coda == 8 else 2)
                ):
                    positions.append(i)
            votes[word].add(tuple(positions))
    return {w: list(next(iter(v))) for w, v in votes.items() if len(v) == 1 and () not in v}


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for lang, train in (("zh", mandarin), ("ko", korean), ("ja", japanese)):
        model = train(root)
        print(lang, len(model), flush=True)
        Path(f"src/puripuly_heart/data/readings_{lang}.json").write_text(
            json.dumps(model, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
        )
