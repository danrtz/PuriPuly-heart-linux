from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from .annotation import ReadingAnnotation, ReadingScheme, ReadingSpan, grapheme_ends, valid_reading
from .japanese import adjusted_tokens
from .resolution import HAN, HANGUL, LanguageRuns

_KANA_TO_HIRAGANA = str.maketrans(
    {code: code - 0x60 for code in (*range(0x30A1, 0x30F7), 0x30FD, 0x30FE)}
)


_TRADITIONAL = str.maketrans(
    "來個們備傳億兒別劃動區參問單國團執報場奮學實寫將專對導師"
    "帶幫幾廠廣後從愛慶應戲擇據數時暫書會東業樂樣機歲氣準滿為"
    "熱現畫當發確禮種節紅給統綠網線練總繼續習聖聲聽臉與華萬蓋"
    "處號裏裡製見視親覺觀訂訊訓試話該認誕說調請謝讀變讓讚買資"
    "賣車軟輕轉這連週進遊運過達遠選還邊醫銀錄錢錯鍵長門開間關"
    "陽隊雙離難電靜領頭頻題風體麼黃點龍",
    "来个们备传亿儿别划动区参问单国团执报场奋学实写将专对导师"
    "带帮几厂广后从爱庆应戏择据数时暂书会东业乐样机岁气准满为"
    "热现画当发确礼种节红给统绿网线练总继续习圣声听脸与华万盖"
    "处号里里制见视亲觉观订讯训试话该认诞说调请谢读变让赞买资"
    "卖车软轻转这连周进游运过达远选还边医银录钱错键长门开间关"
    "阳队双离难电静领头频题风体么黄点龙",
)


_ADVERBS = frozenset("慢慢 轻轻 认真 高兴 开心 悄悄 不断 偷偷 小心 不停 静静 突然".split())


def _mandarin_tone(text: str, syllables: list[str], i: int) -> str:
    char = text[i]
    reading = syllables[i]
    if char not in "一不得个地" or len(text) == 1:
        return reading
    before = text[i - 1] if i else ""
    after = text[i + 1 : i + 2]
    if char == "个" and before and before in "这哪那":
        return "ge"
    if not after or not HAN.fullmatch(after):
        return reading
    if char == "得" and before:
        if (
            before in "我你他她咱们还就都也总又"
            and after in "去来走回做等看买说问上先学把用找换带给"
        ):
            return "děi"
        if (
            before in "说讲做玩跑写唱跳学听看长吃睡过笑打走读开"
            and after in "好对快慢清高很真太不多少开怎见懂像"
        ):
            return "de"
    if char == "地" and i >= 2 and text[i - 2 : i] in _ADVERBS:
        return "de"
    if char not in "一不":
        return reading
    if before == after and before in "看想听试说问走等学找做读玩会能去来要好行对":
        return "yi" if char == "一" else "bu"
    if char == "一" and (
        (before and before in "第初唯统周之二三四五六七八九十百千万零〇一")
        or text.endswith("星期", 0, i)
        or after in "零〇一二三四五六七八九十百千万亿"
        or text.startswith(("一月", "一日", "一号"), i)
    ):
        return "yī"
    if char == "不" and after == "一":
        return reading
    following = syllables[i + 1]
    if any(mark in following for mark in "àèìòùǜ"):
        return "yí" if char == "一" else "bú"
    if char == "一" and any(mark in following for mark in "āēīōūǖáéíóúǘǎěǐǒǔǚ"):
        return "yì"
    return reading


def _mandarin(text: str) -> Iterator[tuple[int, int, str]]:
    from pypinyin import Style, lazy_pinyin

    lookup = text.translate(_TRADITIONAL)
    syllables = lazy_pinyin(lookup, style=Style.TONE, errors=list, v_to_u=True)
    if len(syllables) != len(text):
        return
    for match in HAN.finditer(text):
        index = match.start()
        yield index, index + 1, _mandarin_tone(lookup, syllables, index)


_INSERT_N = re.compile(
    r"^(?:알약|물약|담요(?!양)|색연필|꽃잎|깻잎|나뭇잎|한여름|서울역|학여울|막일|솜이불|맨입|한입|눈요기|집안일|늦여름)"
)
_ASPIRATED = re.compile("[닫굳묻잡입접좁넓높막먹익식찍밝][히혀혔힐힌힘힙]")
_STEMS = str.maketrans("닫굳묻잡입접좁넓높막먹익식찍밝", "다구무자이저조널노마머이시찌발")


def _aspirate(match: re.Match[str]) -> str:
    stem, ending = match.group()
    initial = "ᄎ" if stem in "닫굳묻" else "ᄑ" if stem in "잡입접좁넓높" else "ᄏ"
    ending = unicodedata.normalize("NFD", ending)
    return stem.translate(_STEMS) + unicodedata.normalize("NFC", initial + ending[1:])


def _korean(text: str) -> Iterator[tuple[int, int, str]]:
    from ko_pron import romanise

    for match in HANGUL.finditer(text):
        word = unicodedata.normalize("NFC", match.group())
        word = _ASPIRATED.sub(_aspirate, word)
        compound = _INSERT_N.match(word)
        insert = (
            [2 if compound.group() in {"나뭇잎", "서울역", "집안일"} else 1] if compound else []
        )
        yield *match.span(), romanise(word, "rr", ni=insert)


class ReadingConverter:
    def __init__(self, dictionary_path: Path | None):
        self._dictionary = dictionary_path
        self._tagger = None

    def release_dictionary(self) -> None:
        self._tagger = None

    def _japanese(self, text: str) -> Iterator[tuple[int, int, str]]:
        directory = self._dictionary
        if directory is None:
            raise FileNotFoundError("Japanese dictionary not installed")
        from MeCab import MECAB_NOR_NODE, _MeCab

        if self._tagger is None:
            args = [
                b"",
                b"-C",
                b"-r",
                str(directory / "mecabrc").encode(),
                b"-d",
                str(directory).encode(),
            ]
            self._tagger = _MeCab.Tagger(args)
        node = self._tagger.parseToNode(text)
        offset = 0
        tokens = []
        while node is not None:
            word, node = node, node.next
            base = word.surface
            if not base:
                continue
            start = text.find(base, offset)
            if start < offset or (start > offset and not text[offset:start].isspace()):
                raise ValueError("Japanese token does not match source range")
            offset = start + len(base)
            reading = ""
            if HAN.search(base) and word.stat == MECAB_NOR_NODE:
                fields = next(csv.reader([word.feature]))
                if len(fields) > 17:
                    reading = fields[17].translate(_KANA_TO_HIRAGANA)
            tokens.append((start, base, reading))
        for start, base, reading in adjusted_tokens(text, tokens):
            left, right = 0, len(base)
            while left < right and reading and base[left] == reading[0]:
                left += 1
                reading = reading[1:]
            while left < right and reading and base[right - 1] == reading[-1]:
                right -= 1
                reading = reading[:-1]
            if reading and left < right:
                yield start + left, start + right, reading

    def convert(self, text: str, runs: LanguageRuns) -> tuple[ReadingAnnotation, bool]:
        boundaries = grapheme_ends(text)
        spans = []
        offset = 0
        cacheable = True
        for start, end, language in runs:
            section = text[start:end]
            scheme: ReadingScheme
            if language == "ja":
                tokens, scheme = self._japanese(section), "furigana"
            elif language == "zh":
                tokens, scheme = _mandarin(section), "pinyin"
            else:
                tokens, scheme = _korean(section), "rr"
            try:
                for left, right, reading in tokens:
                    left += start
                    right += start
                    if (
                        left not in boundaries
                        or right not in boundaries
                        or not valid_reading(language, scheme, reading)
                    ):
                        continue
                    if offset < left:
                        spans.append(ReadingSpan(offset, left, text[offset:left]))
                    spans.append(
                        ReadingSpan(left, right, text[left:right], reading, language, scheme)
                    )
                    offset = right
            except Exception:
                cacheable = False
        if offset < len(text):
            spans.append(ReadingSpan(offset, len(text), text[offset:]))
        return ReadingAnnotation(text, tuple(spans)), cacheable
