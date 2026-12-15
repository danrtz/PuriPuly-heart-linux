from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Protocol
from uuid import UUID

from puripuly_heart.domain.models import SpeakerAssignment, SpeakerKey

from .protocol import ReplyOption

StudyExample = tuple[str, str, ReplyOption]


class ReplyStudy(Protocol):
    def examples(self) -> tuple[StudyExample, ...]: ...
    async def explain(self, example: StudyExample) -> str: ...
    def adjust(self, language: str, change: int) -> int | None: ...


def _terms(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", text.casefold())
    terms = set()
    for word in words:
        if re.search(r"[ぁ-ヿ一-鿿가-힣]", word):
            terms.update(word[i : i + 2] for i in range(len(word) - 1))
        elif len(word) >= 4 and word not in {
            "that",
            "this",
            "just",
            "when",
            "what",
            "your",
            "about",
            "have",
            "want",
            "like",
            "with",
            "does",
            "from",
            "where",
            "really",
            "some",
            "then",
        }:
            terms.add(word)
    return terms


class ReplyMemory:
    def __init__(self):
        self.recent: dict[UUID, tuple[str, str]] = {}
        self.earlier: dict[UUID, tuple[str, str]] = {}
        self._labels: dict[SpeakerKey, str] = {}

    def clear(self):
        self.recent.clear()
        self.earlier.clear()
        self._labels.clear()

    def speaker(self, assignment: SpeakerAssignment | None) -> str:
        if assignment is None:
            return "peer"
        attribution = assignment.attribution
        key = attribution.key
        if (
            attribution.state != "identified"
            or key is None
            or not key.local_speaker_id
            or not attribution.source
            or not attribution.speaker_scope_id
            or key.source != attribution.source
            or key.speaker_scope_id != attribution.speaker_scope_id
        ):
            return "peer"
        if key not in self._labels and len(self._labels) >= 64:
            return "peer"
        return self._labels.setdefault(key, f"peer{len(self._labels)+1}")

    def remember(self, uid: UUID, role: str, words: str):
        self.recent[uid] = (role, words.strip()[-220:])
        if len(self.recent) > 14:
            retired = next(iter(self.recent))
            who, old = self.recent.pop(retired)
            if old:
                self.earlier[retired] = (who, old[:96])
                if len(self.earlier) > 50:
                    del self.earlier[next(iter(self.earlier))]

    def forget(self, uid: UUID):
        self.recent.pop(uid, None)
        self.earlier.pop(uid, None)

    def context(self, uid: UUID, role: str, text: str) -> list[tuple[str, str]]:
        available = 1000 - len(text)
        recent = [(role, text)]
        previous = []
        for key, (who, words) in reversed(self.recent.items()):
            if key == uid or not words:
                continue
            if len(words) > available:
                previous.append((who, words[:96]))
                available = 0
            else:
                recent.append((who, words))
                available -= len(words)
        older = previous + list(reversed(self.earlier.values()))
        if not older:
            return recent[::-1]
        query = _terms(" ".join(s for r, s in recent[:3] if r in ("me", role)))
        callback = re.search(
            r"earlier|before|remember|さっき|前に|覚えて|刚才|之前|아까|기억", text, re.I
        )
        matches = []
        for i, (who, words) in enumerate(older):
            if who not in ("me", role):
                continue
            overlap = len(_terms(words) & query)
            if who == "peer" and not overlap:
                continue
            if overlap or callback:
                matches.append((overlap, -i, who, words))
        notes = sorted(sorted(matches, reverse=True)[:3], key=lambda m: m[1])
        return [("earlier " + who, words) for _, _, who, words in notes] + recent[::-1]


def normalized(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


def _close(a: str, b: str) -> bool:
    a, b = normalized(a), normalized(b)
    if not a or not b:
        return False
    return a == b or (
        min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.81
    )


def is_question(row: ReplyOption) -> bool:
    return any(s.endswith(("?", "？", "؟")) for s in (row.text, row.meaning))


def distinct(
    row: ReplyOption, others: tuple[ReplyOption, ...], source: str, translation: str = ""
) -> bool:
    if _close(row.text, source) or _close(row.meaning, translation):
        return False
    if is_question(row):
        if any(is_question(x) for x in others):
            return False
        if any(_close(row.text, part) for part in re.split(r"[。？！?!]", source) if len(part) > 2):
            return False
        if re.search(r"何時|なんじ|what time", source, re.I) and re.search(
            r"何時|なんじ|what time", row.text, re.I
        ):
            return False
        if re.search(
            r"(?:how long|いつから|どのくらい|どれくらい|depuis longtemps|ça fait longtemps)",
            source,
            re.I,
        ) and re.search(
            r"how long|どのくらい|どれくらい|depuis longtemps", row.text + " " + row.meaning, re.I
        ):
            return False
    return not any(
        _close(row.text, item.text) or _close(row.meaning, item.meaning) for item in others
    )


_MOODS = (
    (
        "support",
        r"寂し|悲し|亡くな|落ち込|つらい|辛い|しんど|失恋|孤独|lonely|griev|passed away|depress|heartbroken|难过|伤心|去世|孤独|힘들|슬퍼|외로|triste|falleci|décédé",
    ),
    (
        "privacy",
        r"どこに住|どこ住|本名|何歳|住所|住在哪|几岁|어디 살아|몇 살|how old|real name|where do you live|dónde vives|où habites",
    ),
    (
        "formal",
        r"恐れ入り|ございます|いただき|よろしければ|恐縮|请问|您|습니다|감사합니다|would you mind|much appreciated|je vous",
    ),
    (
        "flirt",
        r"デート|付き合って|口説|ナンパ|かわいいね|cute|flirt|go on a date|约会|데이트|coquet|rendez-vous",
    ),
    (
        "banter",
        r"笑|[wｗ]{2,}|冗談|ツッコミ|ㅋㅋ|哈哈|lol\b|lmao|just kidding|yeah right|as if\b|jaja|mdr\b",
    ),
)


def mood(text: str) -> str:
    return next((label for label, pattern in _MOODS if re.search(pattern, text, re.I)), "neutral")


_QUICK = {
    "ja": {
        "support": "話してくれてありがとう|Thanks for telling me.",
        "privacy": "それは秘密にしておきます|I'd rather keep that private.",
        "flirt": "ちょっと照れるね|That makes me blush a bit.",
        "banter": "そう来たか！|Oh, so that's how it is!",
        "thanks": "こちらこそ、ありがとうございます|Thank you as well.",
        "invite": "ちょっと考えてもいい？|Can I think about it?",
        "schedule": "予定を確認してみるね|Let me check my schedule.",
        "greeting": "こんにちは！|Hi there!",
    },
    "ko": {
        "support": "이야기해 줘서 고마워요|Thanks for telling me.",
        "privacy": "그건 비밀로 할게요|I'd rather keep that private.",
        "thanks": "저도 감사합니다|Thank you too.",
        "greeting": "안녕하세요!|Hello!",
    },
    "zh": {
        "support": "谢谢你愿意告诉我。|Thanks for telling me.",
        "privacy": "这个我想保密。|I'd rather keep that private.",
        "thanks": "不客气！|You're welcome!",
        "greeting": "你好！|Hello!",
    },
    "es": {
        "support": "Gracias por contármelo.|Thanks for telling me.",
        "privacy": "Prefiero no decirlo.|I'd rather keep that private.",
        "greeting": "¡Buenas!|Hi there!",
    },
    "fr": {
        "support": "Merci de m'en parler.|Thanks for telling me.",
        "privacy": "Je préfère garder ça pour moi.|I'd rather keep that private.",
        "greeting": "Salut !|Hi!",
    },
}


def starter(source: str, reply: str, meaning: str, style: str) -> str:
    if meaning != "en" or reply not in _QUICK:
        return ""
    scene = mood(source)
    if scene == "privacy" and re.search(
        r"本名|住所|何歳|住|살아|몇 살|几岁|dónde vives|où habites", source, re.I
    ):
        return _QUICK[reply][scene]
    if scene == "support" and not re.search(
        r"ない|なく|じゃない|no estoy|pas triste|않|没|不难", source
    ):
        return _QUICK[reply][scene]
    if scene == "flirt" and style == "polite":
        return ""
    if re.fullmatch(
        r"(?:こんにちは|やっほー|안녕하세요|你好|hola|salut|bonjour)[!！。\s]*", source, re.I
    ):
        scene = "greeting"
    elif re.search(r"ありがとうございます|ありがとうございました|감사합니다|谢谢你", source):
        scene = "thanks"
    elif style != "polite" and re.search(r"何時(?:が|に|から|なら)|いつがいい|都合.+いい", source):
        scene = "schedule"
    elif style != "polite" and re.search(r"一緒に.+(?:ない|ませんか|どう)|遊ばない", source):
        scene = "invite"
    elif scene == "flirt" and not re.search(r"二人で|デートし|デートに|かわいいね", source):
        return ""
    elif scene == "banter" and (
        style == "polite" or not re.search(r"迷子|方向音痴|冗談|ツッコミ|からか", source)
    ):
        return ""
    return _QUICK[reply].get(scene, "") if scene not in ("privacy", "support") else ""


_DAY_PARTS = (
    r"午前|朝|morning|\d\s*a\.?m\b|上午|早上|오전|matin",
    r"午後|afternoon|\d\s*p\.?m\b|下午|오후|après-midi",
    r"今夜|今晩|tonight|今晚|오늘 밤|ce soir",
    r"明日|あした|\btomorrow\b|明天|내일|demain",
)
_HOURS = ("", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二")


def unconfirmed_time(line: str, previous: str) -> bool:
    if line.rstrip().endswith(("?", "？")):
        return False
    if re.search(r"\bafter\b|以降|より後|過ぎ|之后|이후", previous, re.I) and re.search(
        r"もっと早|早め|earlier|更早|더 일찍", line, re.I
    ):
        return True
    for pattern in _DAY_PARTS:
        if re.search(pattern, line, re.I) and not re.search(pattern, previous, re.I):
            return True
    for hour in re.findall(r"([一二三四五六七八九十]{1,3}|\d{1,2})時(?!間)", line):
        if hour in _HOURS:
            hour = str(_HOURS.index(hour))
        if not re.search(rf"(?<!\d){hour}(?!\d)", previous) and not (
            hour.isdigit() and 0 < int(hour) < len(_HOURS) and _HOURS[int(hour)] + "時" in previous
        ):
            return True
    return False


def japanese_tip(text: str) -> str:
    if "楽しそう" in text:
        return "楽しそう（たのしそう） means “looks fun” or “sounds fun.” Drop the final い from 楽しい（たのしい） and add そう to describe your impression."
    for suffix, note in (
        (
            "てもいい",
            "てもいい asks permission when used as a question. The short ending sounds casual, so use てもいいですか to be more polite.",
        ),
        (
            "てみるね",
            "てみる means “try doing” something. The final ね makes the offer sound friendly.",
        ),
        (
            "ませんか",
            "ませんか is a polite way to invite someone to do something. It leaves them room to decline.",
        ),
        (
            "んですか",
            "んですか asks for a little more background. It sounds interested, but a sharp tone can make it feel probing.",
        ),
        (
            "ですね",
            "です keeps the tone polite. Adding ね invites the other person to share your reaction.",
        ),
        (
            "だね",
            "だね invites agreement in a casual way. Use ですね with someone you’ve just met.",
        ),
    ):
        if text.rstrip("。！？!?").endswith(suffix):
            return note
    return ""


def matches_script(text: str, lang: str) -> bool:
    kana = re.search(r"[ぁ-ヺ]", text)
    hangul = re.search(r"[가-힣]", text)
    han = re.search(r"[一-鿿]", text)
    if lang == "ko":
        return bool(hangul and not kana)
    if lang == "zh":
        return bool(han and not kana and not hangul)
    if lang == "ja":
        return bool((kana or han) and not hangul)
    if lang in ("en", "es", "fr", "it", "de", "pt"):
        return bool(re.search("[a-zA-ZÀ-ž]", text) and not kana and not hangul and not han)
    return True
