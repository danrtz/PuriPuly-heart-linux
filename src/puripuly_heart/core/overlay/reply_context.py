from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Protocol
from uuid import UUID

from puripuly_heart.core.readings.japanese import spicy_context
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

    def context(
        self, uid: UUID, role: str, text: str, translation: str = ""
    ) -> list[tuple[str, str]]:
        available = 1000 - len(text)
        recent = [(role, text)]
        previous = []
        for key, (who, words) in reversed(self.recent.items()):
            if key == uid or not words or listening_cue(words):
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
        focus = _terms(text) | _terms(translation)
        query = _terms(" ".join(s for r, s in recent[1:3] if r in ("me", role)))
        callback = re.search(
            r"earlier|remember|さっき|前に|覚えて|刚才|之前|아까|기억|te acuerdas|tu te souviens",
            text,
            re.I,
        )
        matches = []
        for i, (who, words) in enumerate(older):
            if who not in ("me", role) or listening_cue(words):
                continue
            terms = _terms(words)
            overlap = len(terms & focus)
            if callback and not overlap and terms & query:
                overlap = 0.5
            if overlap:
                matches.append((overlap, -i, who, words))
        if callback and not matches and role != "peer":
            for who, words in older:
                if who == role and not listening_cue(words):
                    return [("earlier " + who, words)] + recent[::-1]
        notes = sorted(sorted(matches, reverse=True)[:3], key=lambda m: m[1])
        return [("earlier " + who, words) for _, _, who, words in notes] + recent[::-1]


_LISTENING = re.compile(
    r"(?:もう答えなくていい|(?:ちょっと|少し)?待ってね[、, ]*考え中|等一下让我想想|잠시만 생각 좀 할게요|え[ーえっ]*と+|あのー+|うんうん|ふんふん|ちょっと待って[、, ]*今考えてる|返事はいらないよ?"
    r"|u+h+|u+m+|m+h+m+|uh[ -]?huh|let me think|no need to (?:reply|respond)"
    r"|음+|어+음+|응응|嗯+|呃+|那个[…]+|déjame pensar|euh+|laisse-moi réfléchir"
    r"|[wｗ]{2,}|笑+|ㅋ{2,}|哈{2,}|(?:ha){2,}|(?:ja){2,}|lol|mdr)"
    r"[\s、,。.!！…〜～ー]*",
    re.I,
)


def listening_cue(text: str) -> bool:
    return not text.strip(" .…。") or bool(_LISTENING.fullmatch(text.strip()))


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
    return any(s.endswith(("?", "？", "؟")) for s in (row.text, row.meaning)) or bool(
        re.search(r"(?:ですか|ますか|ませんか|でしょうか|吗|나요|까요)[。.!！]*$", row.text)
    )


_REACTIONS = tuple(
    re.compile(pattern, re.I)
    for pattern in (
        r"\b(?:congratulations|congrats|you did it|that.s amazing|well done|great job)\b",
        r"\b(?:call me|you can call me|is fine as a name)\b",
        r"\b(?:rough|(?:sounds?|that.s|really|must be) (?:tough|hard))\b",
        r"\b(?:frustrating|frustrated|so annoying|so frustrating|so irritating|maddening|qué rabia|qué coraje)\b",
        r"\b(?:making me blush|got flustered|i.m blushing)\b",
        r"\b(?:sleep well|sweet dreams|rest well|get some rest)\b",
        r"\b(?:no worries|don.t worry|no problem|no big deal|it.s okay|it.s fine|it.s all? ?right|that.s okay)\b",
        r"\b(?:glad to hear|makes me happy|happy you said|thanks, i.m happy)\b",
        r"\b(?:you caught me|you found out|you got me)\b",
    )
)


_PADDING = re.compile(
    r"^(?:[えあうわへ]ー*っ?|うん|そっか|ほんとに|本当に|なんか|まあ|yeah|oh|well|wow|ah|oui|pues|嗯|哈哈|와|아)[、,，!！\s]+",
    re.I,
)
_ENDING = re.compile(
    r"(?:だよね|ですね|だね|だよ|ですよ|です|だな|よね|よ|ね|なあ|かも|かな|～|〜|ー)$"
)


def _core(row: ReplyOption) -> str:
    phrase = row.pronunciation if re.search("[ぁ-ん]", row.pronunciation) else row.text
    spoken = _PADDING.sub("", phrase.strip()).rstrip("！!。？?.…〜～ー ")
    return normalized(_ENDING.sub("", spoken))


def distinct(
    row: ReplyOption, others: tuple[ReplyOption, ...], source: str, translation: str = ""
) -> bool:
    greeting = re.fullmatch(
        r"(?:おっ|あっ|あ|やあ)?[、, ]*(?:こんにちは|おはよう(?:ございます)?|こんばんは|はじめまして|初めまして|おやすみ(?:なさい)?|またね|안녕하세요|你好|hello|good (?:morning|evening|night))[ー！!。、〜~. ]*",
        source,
        re.I,
    )
    if not greeting and (_close(row.text, source) or _close(row.meaning, translation)):
        return False
    if others:
        if re.search(r"(?:した|った|てる|いる|する|くる)んだね[。！!]*$", row.text):
            if not re.search(r"[、，。！!]", row.text.rstrip("。！!")) and _terms(
                row.text
            ) & _terms(source):
                return False
        if re.search(
            r"\b(?:you (?:said|mentioned|wanted)|you like|you.re saying)\b", row.meaning, re.I
        ) and not is_question(row):
            return False
        if re.fullmatch(
            r"(?:わかる|だよね|そう思う|いいです(?:よ)?|大丈夫です|そうだね|うん|そうそう)[。！!]*",
            row.text,
        ):
            return False
        when = re.search(
            r"(?:[一二三四五六七八九十\d]+時(?:半)?(?:以降|から|まで|より前|より後))", row.text
        )
        if when and any(when[0] in prev.text for prev in others):
            return False
        terms = _terms(row.meaning)
        if (
            len(terms) >= 2
            and not is_question(row)
            and any(terms <= _terms(item.meaning) and not is_question(item) for item in others)
        ):
            return False
        core = _core(row)
        if len(core) >= 3 and any(core == _core(item) for item in others):
            return False
    if others and any(
        group.search(row.meaning) and any(group.search(item.meaning) for item in others)
        for group in _REACTIONS
    ):
        return False
    if any(is_question(item) for item in others) and (
        is_question(row) or re.search(r"[?？؟]", row.text + row.meaning)
    ):
        return False
    if any(
        _close(row.text, part)
        for item in others
        for part in re.split(r"[、，。！？!,]", item.text)
        if len(part) >= 3 or (len(part) == 2 and re.fullmatch(r"[一-鿿]+", part))
    ):
        return False
    if is_question(row):
        if re.search(
            r"どこ(?:に|へ)?行|where (?:shall|should|do) we go", source, re.I
        ) and re.search(r"どこ|where\b", row.text + " " + row.meaning, re.I):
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


_DATE_INVITE = re.compile(
    r"(?<!アップ)デート(?:しない|しよう|しませんか|に行かない|に行こう|どう)(?:よ|か|かな)?[?？!！。～〜 ]*$"
)
_SETBACK = r"(?:落ちた|クラッシュ|失敗|負けた|壊れた|最悪|ミスった|切断された|(?:接続|通信|回線).{0,5}切れ|crashed|broke again|又掉线|又断线|崩溃了|闪退了|또 튕|게임.{0,6}꺼졌|se cayó|encore planté)"
_IRONY = r"(?:最高|さすが|great|perfect|真棒|좋네|genial|génial|super)"
_MOODS = (
    (
        "space",
        r"(?:(?:一人|ひとり)に|そっと)して(?:ほしい|欲しい|ください|くれる|ね|[。！]|$)|(?:一人|ひとり)(?:になりたい|でい(?:たい|させて)|で居たい)(?!わけじゃ|[？?])|leave me alone|need some space|want to be alone|혼자 있고 싶|让我静静|想一个人待|déjame sol[oa]|laisse-moi seul",
    ),
    (
        "boundary",
        r"話したくな[いく]|からかわないで|stop teasing|别逗我了|놀리지 마|聞かないで|触れないで|やめて(?:ほしい|ください|[。！]|$)|don't want to talk about|rather not discuss|drop the subject|그만해|말하고 싶지 않|不想谈|不想聊|不想.{0,8}(?:说话|聊天)|(?:얘기|대화|말)(?:하고|하기|하기가) 싶지 않|말 걸지 마|no quiero hablar|pas envie d.en parler",
    ),
    (
        "repair",
        r"(?:ごめん|すみません|sorry|미안|对不起|pardon|perdón).{0,18}(?:冗談|からか|joking|kidding|농담|玩笑|blagu|broma)|冗談.{0,12}(?:ごめん|すみません)",
    ),
    (
        "farewell",
        r"(?:もう寝る|そろそろ(?:寝|落ち|抜け)|おやすみ|good night|gotta go|잘 자|晚安|bonne nuit|buenas noches|bonne soirée|hasta mañana|またね|^また今度[。！!ね〜]*$|お先に失礼|잘자|明天见)[^？?]{0,8}$",
    ),
    (
        "support",
        r"(?:友達|友だち)と(?:けんか|喧嘩|ケンカ)し(?:た|ちゃった)|(?:寂し|さみし|さびし|悲し)(?!くな)|亡くな|落ち込|つらい|辛い|しんど|失恋|孤独|lonely|griev|passed away|depress|heartbroken|难过|伤心|去世|孤独|힘들|되는 일이 없|全然うまくいかない|什么都做不好|슬퍼|외로|triste|falleci|décédé",
    ),
    (
        "privacy",
        r"どこに住|どこ住|本名|何歳|住所|住在哪|几岁|어디 (?:살아|사세요|사시)|몇 살|how old|real name|where do you live|dónde vives|où habites",
    ),
    (
        "flirt",
        r"(?<!アップ)デート(?:し|に行|どう)|(?<!アップ)デート[？?]|(?:私と|僕と|俺と)付き合って|口説いてる|(?:その声|声を?聞いてると|君と|君の).{0,10}(?:ドキドキ|照れる)|go on a date|约会吗|(?<!업)데이트할|salir conmigo|sortir avec moi",
    ),
    (
        "nervous",
        r"緊張(?:してる|しています|する|しちゃ|するな)(?![？?])|不安なんだ|i.m (?:a (?:little|bit) )?nervous|有点紧张|긴장돼|estoy nervios[oa]|j.ai le trac",
    ),
    (
        "compliment",
        r"(?:日本語|英語|韓国語|中国語|歌|発音|話し方).{0,8}(?:上手|うまい|上手い|うまっ|すごい)(?!になり|くなり)|(?:アバター|アバタ|服|衣装|髪型|声|絵).{0,12}(?:かわい|可愛|素敵|いいね|似合|かっこい)|(?:cute|nice|great) (?:avatar|outfit|voice)|你.{0,4}(?:衣服|衣裳|发型|头像).{0,6}(?:好看|漂亮)|(?:옷|머리|아바타).{0,8}잘 어울",
    ),
    (
        "frustration",
        rf"{_SETBACK}.{{0,12}}(?:{_IRONY}|笑|[wｗ]{{2,}}|lol)|{_IRONY}.{{0,12}}{_SETBACK}",
    ),
    (
        "tired",
        r"疲れ(?:た|ちゃった|ました|ちゃって)(?!ら|人|時)|眠くなってきた|i.m (?:so |a bit )?(?:tired|worn out|exhausted)|好累|피곤해|estoy cansad[oa]|je suis (?:crevé|fatigué)",
    ),
    (
        "apology",
        r"お待たせ|(?:ごめん|すまん|すみません|申し訳).{0,10}(?:待たせ|遅れ)|(?:遅れ|待たせ).{0,10}(?:ごめん|すみません|申し訳)|sorry (?:for being|i.m) late|来晚了|늦어서 미안|désolé.{0,8}retard|perdón por (?:el retraso|llegar tarde)",
    ),
    (
        "permission",
        r"(?:ても|でも)(?:いい|よろしい)(?:です)?か|would you mind if|is it (?:okay|ok) if|可以.{0,8}吗|해도 돼",
    ),
    (
        "milestone",
        r"(?:受かった|優勝した|合格した|クリアできた|やっと.{1,10}できた)(?:よ|んだ|ぞ|わ|ね|んです)?[!！。ー～〜]*$|(?:finally (?:passed|won|finished)|enfin réussi|por fin (?:aprobé|gané)|终于.{1,8}(?:成功|通过)了|드디어.{1,8}했어)[^?？]*$",
    ),
    (
        "invitation",
        r"^(?!.*デート).*(?:遊ばない[？?]|遊びませんか|見に(?:来る|くる|来ませんか|きませんか)[？?]$|一緒に.{0,10}(?:遊ばない|行かない|行こう|しない|どう)(?:[？?！!。～〜]|$))|\b(?:do you want to|wanna) (?:play|hang out)|一起.{1,8}吗|같이.{1,8}래",
    ),
    (
        "shared",
        r"(?:綺麗|きれい|すごい|いい景色|美味しい|楽しかった|かわいい)(?:だ|だった|よ|だよ|かった|です)?ね[～〜！!。]*$|(?:景色|夕焼け|夜景|空|海|星|眺め|風景).{0,6}(?:きれい|綺麗)すぎる[!！。]*$",
    ),
    (
        "formal",
        r"恐れ入り|ございます|いただき|よろしければ|恐縮|请问|您|습니다|감사합니다|would you mind|much appreciated|je vous",
    ),
    (
        "banter",
        r"笑|[wｗ]{2,}|冗談|ツッコミ|ㅋㅋ|哈哈|lol\b|lmao|just kidding|yeah right|as if\b|jaja|mdr\b|je plaisante|es broma",
    ),
)


_REPORTED = re.compile(
    r"(?:って|と)(?:昨日|よく|前に|さっき)?(?:言われ|言って|言った|褒め|言えば|聞いた)|んだって|って聞|"
    r"^(?:彼|彼女|友達|うちの|この子|あの子|その子|あの人|弟|妹|兄|姉)|"
    r"(?:夸我|说我|说他|说她|저보고|저한테.{0,16}(?:했|칭찬)|다고 했)"
)
_PRAISE = re.compile(
    r"(?:日本語|英語|発音|話し方|中国語|韓国語|アバター|髪型|歌|服|声|衣装|絵).{0,16}(?:上手|うま|素敵|自然|すごい|かわい|可愛|似合)|"
    r"(?:日语|英语|中文|汉语).{0,10}(?:厉害|自然|好|棒)|(?:영어|일본어|한국어).{0,12}(?:잘하|잘한|잘해|칭찬)"
)
_DIRECT_NAME = re.compile(
    r"^(?:(?:ねえ|おい|喂)[、，, ]*)?(?:[ァ-ヺー]{2,9}(?:さん|ちゃん|くん|君)?|[一-鿿ぁ-ん]{1,5}(?:さん|ちゃん|くん|君)|"
    r"(?=[A-Za-z]+[、，:：])[A-Z][a-zA-Z0-9]{1,11}|(?:小|阿|老)[一-鿿]{1,2})[、,，:：\s]|^[가-힣]{2,4}(?:아|야|씨|님)[,，\s]"
)
_SIDE_NOTE = re.compile(
    r"^(?:ちょっと|一旦)?(?:マイク|音量|音声|ミュート|離席|トイレ|afk\b|brb\b|one sec\b|麦克风|마이크)",
    re.I,
)


def dialogue_thread(turns: list[tuple[str, str]]) -> list[tuple[str, str]]:
    who, source = turns[-1]
    if (
        len(turns) < 3
        or not re.fullmatch(r"peer\d+", who)
        or not _DRY_REACTION.fullmatch(source.strip("¡! "))
    ):
        return turns
    for i in range(len(turns) - 2, max(-1, len(turns) - 5), -1):
        role, text = turns[i]
        if role == who:
            return turns[: i + 1] + [turns[-1]]
        if not _SIDE_NOTE.search(text) or len(text) > 24 or re.search(_SETBACK, text, re.I):
            break
    return turns


def mood(text: str) -> str:
    if _DIRECT_NAME.match(text) and not re.match(
        r"^(?:マイク|ゲーム|アバター|ホント|スープ|ラーメン|カレー|ゴメン|ナイス|メタル|ギター|아니야|뭐야|진짜야|괜찮아|좋아|오랜만이야|오늘이야|여기야|그거야|다행이야|Hey|Hello|Hi|Wow|Sorry|Okay|Thanks|Well|Oh|Actually|Hola|Salut|Oui|Merci)[、，, ]",
        text,
    ):
        return "addressed"
    praise = _PRAISE.search(text)
    if praise:
        if _THIRD_PERSON.search(text) and not re.search(r"って言われ|と褒め|とほめ|って褒め", text):
            return "observer"
        if re.search(r"嫌|うんざり|苦手|やめて|って言えば|って言わないで", text):
            return "boundary" if re.search("やめて|言わないで", text) else "observer"
        if _REPORTED.search(text) or re.search(r"[「『].*(?:上手|うまい|すごい)", text):
            return "reported"
        if re.search(
            r"(?:上手|うまく|自然|かわいく|良く|上手く)(?:じゃ|では)?(?:な[いく]|ありません)|下手|褒めてない|と思ったけど|不太好|못하",
            text,
        ):
            return "criticism"
        if re.search(
            r"(?:日本語|英語|発音).{0,10}自然(?:です|だ)?ね|(?:你的|你).{0,10}(?:说得|厉害)|(?:한국어|영어|일본어).{0,8}잘하시",
            text,
        ):
            return "compliment"
    if re.search(
        r"(?:一人|ひとり).{0,6}(?:たくない|たいわけじゃない|たいわけではない|たいんじゃな)|不想一个人|不是想一个人|혼자.{0,10}(?:싫|아니|않)",
        text,
    ):
        return "company"
    if re.search(
        r"(?:話したくない|やめてほしい)(?:わけじゃ|わけでは)|落ち込んで(?:なんか)?ない|冗談じゃなく",
        text,
    ):
        return "neutral"
    if re.search(
        r"(?:その|この|今の)話(?:題)?(?:は|を)?(?:もう)?(?:いい|しないで|やめ|終わり)|その冗談.{0,6}好きじゃない|話(?:題)?を変えよう|换个话题|다른 얘기 하자|别再问|그 얘기.{0,10}그만|얘기.{0,10}하지 말",
        text,
    ):
        return "boundary"
    if re.search(
        r"放っておいて|静一静|誰とも話したくない|不想跟任何人说话|아무하고도 얘기하고 싶지 않", text
    ):
        return "space"
    if re.search(r"辛い", text) and spicy_context(text, text.index("辛い")):
        return "neutral"
    if re.search(r"辛すぎ|太辣|好辣|很辣|매워", text):
        return "spicy"
    if re.search(r"怖|恐|嫌", text):
        text = text.replace("ドキドキ", "")
    tone = next((label for label, pattern in _MOODS if re.search(pattern, text, re.I)), "neutral")
    if (
        tone in ("space", "boundary", "support", "invitation", "farewell", "nervous")
        and _REPORTED.search(text)
        and not text.startswith(("友達と", "友だちと"))
    ):
        return "observer"
    return tone


_DRY_REACTION = re.compile(
    r"(?:もう|いやあ?|ほんと|ああ|うわ|はあ|まあ|やっぱり|oh|well|just|완전|아주|참|真是|真|太|qué|bah|ah)?[、,\s…]*"
    rf"(?:{_IRONY}|素晴らしい|すばらしい|すごい|最高かよ|nice|fantastic|brilliant|太好了|棒极了|棒|厉害|좋다|대단하네|parfait|magnífico)"
    r"(?:だね|だなあ?|だよ|だわ|ですね|ね|です|かよ|啊|呀|了|な|よ)?[ー〜笑wｗㅋ哈.…。、!！ \-]*",
    re.I,
)
_THIRD_PERSON = re.compile(
    r"あの(?:人|子|二人)|あいつ|彼女|彼の|彼が|彼は|あの方|その人|友達の|さんの|ちゃんの|くんの|those two|their (?:voice|avatar)",
    re.I,
)


def conversation_mood(turns: list[tuple[str, str]]) -> str:
    turns = dialogue_thread(turns)
    who, text = turns[-1]
    tone = mood(text)
    if tone in ("space", "boundary", "repair", "support", "privacy", "farewell"):
        return tone
    prior, words = turns[-2] if len(turns) > 1 else ("", "")
    known = bool(re.fullmatch(r"peer\d+", who))
    same = prior == who and known
    if tone in ("neutral", "banter") and re.fullmatch(
        r"(?:ちょっとね|まあね|別に|なんでもない|それだけ|まあいいや|哈哈|算了|그냥|never mind|nothing|forget it|nada|laisse tomber)[ .。、…〜笑ｗw!！]*",
        text,
        re.I,
    ):
        recent = turns[-5:-1] if known else turns[-2:-1]
        last = next((s for r, s in reversed(recent) if r == who), "")
        if last and mood(last) in ("space", "boundary"):
            return "listening"
    if (
        same
        and re.search(r"照れ(?:る|ちゃ|ます)|恥ずかし", text)
        and re.search(r"(?:一緒に|君と|話してると).{0,12}(?:落ち着く|楽しい|嬉しい|安心)", words)
    ):
        return "warm"
    if tone in ("compliment", "flirt") or re.search(r"(?<!アップ)デートみたい", text):
        if _THIRD_PERSON.search(text) or (
            same and _THIRD_PERSON.search(words) and not re.search(r"君|あなた|その声", text)
        ):
            return "observer"
        if "デートみたい" in text and not re.search(r"嫌|やめ|違う|じゃない|みたいな", text):
            return "flirt"
    if (
        prior == "me"
        and _DRY_REACTION.fullmatch(text.strip())
        and re.search(
            r"(?:friend|sister|brother|partner|teammate|they|she|he) (?:made|built|designed|drew|created|wrote)\b|(?:友達|友人|仲間|彼|彼女)が(?:作|描|書)",
            words,
            re.I,
        )
    ):
        return "observer"
    if not known and _DRY_REACTION.fullmatch(text.strip("¡! ")) and tone in ("neutral", "banter"):
        for role, phrase in reversed(turns[-3:-1]):
            if role == "me" and re.fullmatch(
                r"(?:oh|wow|oh wow|oh no|oh dear|うん|えっ)[!.… ]*", phrase, re.I
            ):
                continue
            if (
                role == "peer"
                and re.search(_SETBACK, phrase, re.I)
                and not re.search(r"直った|解決|復活|戻れた|fixed|solved|recovered", phrase, re.I)
            ):
                return "setback"
            break
    if tone not in ("neutral", "shared", "banter"):
        return tone
    if _DRY_REACTION.fullmatch(text.strip("¡! ")) and re.fullmatch(r"peer\d+", prior):
        if not same:
            return "ambiguous"
        if re.search(_SETBACK, words, re.I) and not re.search(
            r"直った|解決|復活|fixed|solved|recovered", words, re.I
        ):
            return "frustration"
        if mood(words) == "milestone":
            return "milestone"
    if same and len(text) <= 30 and tone in ("neutral", "banter") and mood(words) == "support":
        if re.search(
            r"笑うしか|いいけどね|まあいい|なんでもない|笑$|ㅋㅋ|哈哈|lol$|just laughing",
            text,
            re.I,
        ) and not re.search(r"話変|ところで|[?？]", text):
            return "support"
    if (
        prior == "me"
        and re.search(r"すごく上手|上手じゃん|うまいね|上手だね", text)
        and re.search(r"learn|practic|studying|勉強|練習", words, re.I)
    ):
        return "compliment"
    return tone


def focused_dialogue(turns: list[tuple[str, str]]) -> list[tuple[str, str]]:
    turns = dialogue_thread(turns)
    who, source = turns[-1]
    if who == "peer":
        return turns
    if (
        len(turns) > 1
        and turns[-2][0] not in (who, "me")
        and _DRY_REACTION.fullmatch(source.strip("¡! "))
    ):
        return turns[-1:]
    focus = _terms(source)
    return [
        (r, line)
        for r, line in turns
        if r.removeprefix("earlier ") in (who, "me") or (focus and focus & _terms(line))
    ]


_QUICK = {
    "ja": {
        "support": "話してくれてありがとう|Thanks for telling me.",
        "privacy": "それは秘密にしておきます|I'd rather keep that private.",
        "banter": "そう来たか！|Oh, so that's how it is!",
        "thanks": "こちらこそ、ありがとうございます|Thank you as well.",
        "schedule": "予定を確認してみるね|Let me check my schedule.",
        "greeting": "こんにちは！|Hi there!",
    },
    "ko": {
        "frustration": "아이고, 답답하겠어요|Oh no, that sounds frustrating.",
        "support": "이야기해 줘서 고마워요|Thanks for telling me.",
        "privacy": "그건 비밀로 할게요|I'd rather keep that private.",
        "thanks": "저도 감사합니다|Thank you too.",
        "greeting": "안녕하세요!|Hello!",
    },
    "zh": {
        "frustration": "哎，这也太烦了吧。|Ugh, that’s so frustrating.",
        "support": "谢谢你愿意告诉我。|Thanks for telling me.",
        "privacy": "这个我想保密。|I'd rather keep that private.",
        "thanks": "不客气！|You're welcome!",
        "greeting": "你好！|Hello!",
    },
    "es": {
        "frustration": "Uf, qué rabia.|Ugh, how annoying.",
        "support": "Gracias por contármelo.|Thanks for telling me.",
        "privacy": "Prefiero no decirlo.|I'd rather keep that private.",
        "greeting": "¡Buenas!|Hi there!",
    },
    "fr": {
        "frustration": "Ah mince, quelle galère !|Oh no, what a pain!",
        "support": "Merci de m'en parler.|Thanks for telling me.",
        "privacy": "Je préfère garder ça pour moi.|I'd rather keep that private.",
        "greeting": "Salut !|Hi!",
    },
}


def japanese_register(source: str, style: str) -> bool:
    return style == "polite" or (
        style != "casual"
        and bool(
            re.search(
                r"です|ます|ました|ません|ください|でしょう|ございます|でした|いただき|失礼します|申し訳",
                source,
            )
        )
    )


_CASUAL = re.compile(r"だよ|だね|じゃん|だろ|ちゃった|だな|だっけ|だぞ|しよう|っす|[笑ｗ]")


def reply_style(turns: list[tuple[str, str]], style: str) -> str:
    speaker, source = turns[-1]
    if style != "auto":
        return style
    known = bool(re.fullmatch(r"peer\d+", speaker))
    for who, text in reversed(turns if known else turns[-1:]):
        if who != speaker or re.search(r"って言|と言|らしい|[「『]", text):
            continue
        if re.search(
            r"タメ口で(?:いい|大丈夫|話(?:そう|して|せば))|(?:敬語|丁寧に話さ)(?:じゃなくて|なしで|使わなくて|でなくて|なくても)(?:いい|大丈夫)|敬語(?:は|を)?やめ",
            text,
        ):
            return "casual"
        if re.search(
            r"(?:敬語|丁寧語)で(?:お願い|話|お話)|タメ口(?:は|を)?(?:やめ|苦手|で話さないで)", text
        ):
            return "polite"
    if not known or len(source) > 18:
        return style
    if _CASUAL.search(source):
        return style
    for who, text in reversed(turns[:-1]):
        if who != speaker or re.search(r"って言|と言|らしい|[「『]", text):
            continue
        if japanese_register(text, style):
            return "polite"
        if _CASUAL.search(text):
            break
    return style


def japanese_responses(source: str, tone: str, style: str, previous: str) -> str:
    polite = japanese_register(source, style)
    if (
        tone == "compliment"
        and re.search(
            r"(?:日本語|英語|韓国語|中国語|歌|発音|話し方).{0,8}(?:上手|うまい|うまっ|すごい)",
            source,
        )
        and not re.search(
            r"あの|あいつ|彼|この人|さん|ちゃん|くん|なりたい|なり方|上手に|ですか|[？?]", source
        )
    ):
        if style == "brief":
            return "ありがとうございます！|Thank you!" if polite else "ありがとう！|Thanks!"
        return (
            "ありがとうございます。励みになります|Thank you. That's encouraging.\nまだまだですが、嬉しいです|I still have a lot to learn, but I’m glad."
            if polite
            else "ありがとう！まだまだだけどね|Thanks! I've still got a ways to go, though.\nもっと話してみようかな|Maybe I should try speaking more.\nそう言ってもらえると嬉しいな|I'm glad to hear you say that."
        )
    if (
        tone == "flirt"
        and _DATE_INVITE.search(source)
        and not re.search(r"彼|あの人|さんと|友達と|ちゃんと|くんと|二人は", source)
    ):
        return (
            "お誘いありがとうございます|Thanks for asking.\nまずは友達としてお話ししたいです|I'd like to talk as friends first."
            if polite
            else "え、急だね！|Oh, that's sudden!\nまずは友達からがいいな|I'd rather start as friends.\nごめん、そういうつもりじゃないんだ|Sorry, I don't see it that way."
        )
    if (
        tone == "flirt"
        and re.search(r"(?:その声|声を?聞いてると).{0,8}ドキドキ", source)
        and not re.search(r"怖|恐|嫌|[?？]", source)
    ):
        return (
            "そう言われると照れますね|That makes me blush.\nそう言ってもらえて嬉しいです|That's nice to hear."
            if polite
            else "え、照れるなあ|Oh, you're making me blush.\nふふ、ありがとう|Hehe, thanks.\n褒め上手だね|You’re good at giving compliments."
        )
    if (
        tone == "nervous"
        and re.search(r"初めて|初参加", source)
        and not re.search(r"誰|[?？]|友達|彼|さん", source)
    ):
        return (
            "初めてだと緊張しますよね|It’s natural to feel nervous your first time.\nゆっくりで大丈夫ですよ|Take your time."
            if polite
            else "初めてだと緊張するよね|The first time can be nerve-racking.\nゆっくりでいいよ|Take your time."
        )
    if (
        tone == "farewell"
        and re.search(r"寝る|おやすみ", source)
        and not re.search(r"寝るな|寝る前|寝るの|寝る[？?]|おやすみの日|[?？]", source)
    ):
        return (
            "おやすみなさい、また今度！|Good night, see you next time!\nゆっくり休んでくださいね|Get some rest.\n今日はありがとうございました|Thanks for today."
            if polite
            else "うん、おやすみ！|Alright, good night!\nいい夢見てね|Sweet dreams!\nまた遊ぼうね|Let's hang out again."
        )
    if (
        tone == "neutral"
        and not previous
        and re.search(r"(?:どっち|どちら)(?:の方)?が好き(?:ですか|なの)?[？?。]*$", source)
    ):
        return (
            "迷いますね|That's a tough choice.\nどちらがおすすめですか？|Which would you recommend?"
            if polite
            else "うーん、迷うなあ|Hmm, that's a tough choice.\nそっちはどっち派？|Which do you prefer?"
        )
    if tone == "flirt" and re.search(r"(?<!アップ)デートみたい", source):
        return (
            "そう言われると照れますね|That's making me blush.\nいい雰囲気ですね|It's a nice atmosphere."
            if polite
            else "言われてみればね|Now that you mention it, yeah.\nふふ、なんか照れるね|Hehe, it's a little embarrassing.\nこうやって話すの楽しいね|It's fun chatting like this."
        )
    if tone == "banter" and re.fullmatch(
        r"(?:なんてね[、, ]*|今のは)?冗談(?:だよ|だからね|です|だって)?[!！。笑ｗw〜]*", source
    ):
        return (
            "そうだったんですね|Oh, I see.\n本気にしちゃいました|I took you seriously."
            if polite
            else "なんだ、冗談か！|Oh, you were kidding!\nもう、びっくりしたよ|You had me going there!"
        )
    if tone == "observer" and re.search(r"デートみたい", source):
        return (
            "仲が良さそうですね|They seem close.\nどうなんでしょうね|I wonder."
            if polite
            else "仲よさそうだね|They seem close.\nどうなんだろうね|I wonder."
        )
    if tone == "observer" and _DRY_REACTION.fullmatch(source):
        return (
            "本当にすごいですよね|It really is impressive.\nいいですよね|It's nice, isn't it?"
            if polite
            else "ほんと、すごいよね|It really is impressive.\nいいでしょ！|Pretty nice, right?"
        )
    if tone == "warm":
        return (
            "そう言ってもらえて嬉しいです|I'm happy to hear that.\nゆっくりお話ししましょう|Let's take our time chatting."
            if polite
            else "そう言ってくれて嬉しいな|I'm glad you said that.\nこっちまで照れちゃうよ|Now you're making me blush too."
        )
    if tone == "repair":
        return (
            "わかりました。伝えてくれてありがとうございます|I understand. Thanks for explaining.\n次からは気をつけてくださいね|Please be careful next time."
            if polite
            else "そっか、言ってくれてありがとう|I see. Thanks for explaining.\n次はやめてね|Please don't do that again."
        )
    if (
        tone == "banter"
        and re.search(r"さすが|天才|名人|プロ|案内役", source)
        and re.search(
            r"\b(?:terrible|awful|hopeless|missed|failed|lost|worst|bad at)\b|苦手|迷子|失敗|下手",
            previous,
            re.I,
        )
    ):
        return (
            "期待しないでくださいね|Don't get your hopes up.\nそれは買いかぶりですよ|You're giving me too much credit."
            if polite
            else "ハードル上げないでよ！|Don't set the bar so high!\n期待しないでね|Don't get your hopes up!"
        )
    if tone == "space":
        return (
            "わかりました。失礼しますね|Of course. I'll leave you be."
            if polite
            else "わかった、またね|Okay, see you later.\nうん、ゆっくりしてね|Okay, take your time."
        )
    if tone == "boundary":
        return (
            "わかりました|Understood.\nすみませんでした|I'm sorry."
            if polite
            else "うん、わかった|Okay, I understand.\nごめんね、もうやめるね|Sorry, I'll stop."
        )
    if re.search(
        r"(?:マイク|音量|私の声|僕の声|俺の声).{0,14}(?:小さ|大き|でか|デカ|聞こえ|うるさ|どう).{0,6}(?:か|[?？]|かな|ない)[。?？!！]*$",
        source,
    ):
        return (
            "もう少し話してもらえますか？|Could you speak a little more?"
            if polite
            else "ちょっとマイクテストしようか|Let's do a quick mic check.\nこっちの音量も確認するね|Let me check my volume too."
        )
    if tone == "privacy":
        return (
            "それは秘密にしておきます|I'd rather keep that private.\n別の話にしましょう|Let's change the subject."
            if polite
            else "それは秘密だよ|That's a secret.\n違う話にしようよ|Let's talk about something else."
        )
    if re.search(
        r"聞き取れなかった|聞こえなかった|もう一度言って|もう一回言って", source
    ) and not re.search(r"誰|ほかの|他の|音楽|ゲーム音|って言|なかった[？?]", source):
        return (
            "もう一度言いますね|I'll say it again.\nゆっくり話しますね|I'll speak slowly."
            if polite
            else "もう一回言うね|I'll say it again.\nゆっくり話すね|I'll speak slowly."
        )
    return ""


def outing(source: str, previous: str, style: str) -> str:
    if not re.search(
        r"(?:どこ(?:に|へ)?行(?:こう|く|きましょう)|何しよう|何する)(?:か|かな|かね)?[？?。]*$",
        source,
    ) or re.search(r"don['’]t|not\b|can['’]t|no longer|instead|嫌|やめ|ない|無理", previous, re.I):
        return ""
    polite = japanese_register(source, style)
    if re.search(
        r"静かな|落ち着いた|quiet (?:place|spot|world|somewhere)|somewhere quiet", previous, re.I
    ):
        return (
            "静かなカフェはどうですか？|How about a quiet café?\n人の少ない所にしましょう|Let's find somewhere less crowded."
            if polite
            else "静かなカフェとかどう？|How about a quiet café?\n人の少ないとこにしようよ|Let's find somewhere less crowded."
        )
    if re.search(r"星空|星を見|\bstars\b|stargaz", previous, re.I):
        return (
            "星が見えるワールドはどうですか？|How about a world with stars?"
            if polite
            else "星が見えるワールドはどう？|How about a world with stars?"
        )
    if re.search(
        r"写真を撮|photography|(?:take|taking) (?:some )?(?:photos|pictures)", previous, re.I
    ):
        return (
            "写真が撮れる場所に行きませんか？|Shall we go somewhere for photos?"
            if polite
            else "景色のいいとこで写真撮ろうよ|Let's take photos somewhere scenic."
        )
    return ""


def generic(row: ReplyOption) -> bool:
    return normalized(row.text) in {
        "そうなんだ",
        "へえそうなんだ",
        "えそうなんだ",
        "なるほど",
        "そうですね",
        "わあすごいね",
        "そっかまたか",
        "えそうなの",
        "へえそうか",
        "うんそうだね",
        "そういうことか",
        "yaveo",
        "ahjevois",
        "알겠어",
        "原来是这样",
        "그렇군요",
        "그렇구나",
        "原来如此",
        "是这样啊",
        "isee",
        "ahbon",
        "entiendo",
    }


def starter(source: str, reply: str, meaning: str, style: str, *, scene: str | None = None) -> str:
    if meaning != "en" or reply not in _QUICK:
        return ""
    scene = scene or mood(source)
    if reply == "ja":
        polite = japanese_register(source, style)
        if (
            scene == "neutral"
            and re.search(
                r"[くるうむすぐぶつ]のが好き(?:なんだ|です|だよ|でさ|なの)?[！!。]*$", source
            )
            and not re.search(r"誰|さん|友達|彼|[？?]", source)
        ):
            return (
                "どんなところが好きなんですか？|What do you enjoy about it?\n楽しそうですね|That sounds fun."
                if polite
                else "どんなところが好きなの？|What do you enjoy about it?\nなんか楽しそう！|That sounds fun!"
            )
        if scene == "neutral" and re.search(
            r"(?:音楽|曲|BGM).{0,10}(?:落ち着く|癒される|いい|好き)(?:です)?ね[！!。〜]*$",
            source,
            re.I,
        ):
            return (
                "ずっと聴いていたくなりますね|I could listen to this for hours.\nこの雰囲気に合いますね|It suits the mood."
                if polite
                else "ずっと聴いてたいね|I could listen to this for hours.\nこの雰囲気にぴったりだね|It really fits the mood."
            )
        if (
            scene == "apology"
            and re.search(r"遅れ|待たせ", source)
            and not re.search(r"行けな|遅れそう|遅れる|待たせる|まだ|これから", source)
        ):
            return (
                "いえいえ、大丈夫ですよ|No worries at all.\n来てくださってありがとうございます|Thanks for coming."
                if polite
                else "全然、気にしないで！|No worries at all!\n来てくれてありがとう！|Thanks for coming!"
            )
        if (
            scene == "shared"
            and re.search(r"景色|夕焼け|夜景|空|海|星|眺め|風景|ワールド", source)
            and not re.search(r"曲|音楽|BGM", source, re.I)
        ):
            return (
                "ずっと見ていたくなりますね|I could look at this all day.\nここで写真を撮りませんか？|Shall we take a picture here?"
                if polite
                else "ずっと見てられるね|I could look at this all day.\nここで写真撮らない？|Want to take a picture here?"
            )
        if scene == "tired" and not re.search(r"[?？]|疲れたら|疲れたけど", source):
            return (
                "お疲れさまです|Sounds like a long day.\n無理しないでくださいね|Take it easy."
                if polite
                else "そっか、お疲れさま|Sounds like a long day.\n無理しないでね|Take it easy."
            )
        if scene == "milestone":
            return (
                "おめでとうございます！|Congratulations!\n私も嬉しいです|I'm happy for you too."
                if polite
                else "やったね、おめでとう！|You did it! Congrats!\nこっちまで嬉しくなるよ|That makes me happy too."
            )
        if scene == "farewell":
            if re.search(r"寝る|おやすみ", source):
                return ""
            return (
                "またお話ししましょう！|Let's chat again sometime!\nお話しできてよかったです|It was nice talking to you."
                if polite
                else "うん、また遊ぼうね！|Yeah, let's hang out again!\n話せてよかったよ|I'm glad we got to talk."
            )
        if scene == "invitation" and not re.search(r"デート|付き合", source):
            if re.search(r"見に(?:来|く)る|見に(?:来|き)ませんか", source):
                return (
                    "ぜひ見てみたいです|I'd love to see it.\nまた今度でもいいですか？|Could we do it another time?"
                    if polite
                    else "見てみたい！|I'd love to see it!\nまた今度でもいい？|Could we do it another time?"
                )
            if polite:
                return "誘ってくれてありがとうございます|Thanks for inviting me.\n予定を確認してみますね|Let me check my schedule."
            if re.search(r"明日|週末|今夜|今晩|土曜|日曜", source) and not re.search(
                r"時|ころ|ごろ|朝|昼|夕方|くらい", source
            ):
                return "いいね、何時ごろ？|Sounds good, around what time?\nちょっと予定見てみるね|Let me check my schedule.\n今回はやめとくね|I’ll sit this one out."
            return "誘ってくれてありがとう！|Thanks for inviting me!\nまた今度でもいい？|Could we do it another time?"
        if (
            scene == "compliment"
            and re.search(r"その|君の|あなたの|上手じゃん|すごく上手|上手だね|うまいね", source)
            and not re.search(r"なりたい|なり方|上手に|ですか|[？?]", source)
        ):
            return (
                "ありがとうございます！|Thank you!"
                if polite
                else "ありがとう、うれしい！|Thanks, that makes me happy!\nえ、ほんと？よかった！|Oh, really? I'm glad!"
            )
        if scene == "ambiguous":
            return "何かありましたか？|What happened?" if polite else "何かあった？|What happened?"
        if scene == "frustration":
            return (
                "それは困りますね|That's frustrating." if polite else "それはきついね|That's rough."
            )
        if scene == "banter" and re.search(r"また迷子[？?]|方向音痴だね", source) and not polite:
            return "バレちゃったか|You caught me."
        if scene == "support" and re.search(r"亡くな|悲し|寂し|さみし", source):
            return (
                "それはつらいですね|That must be hard."
                if polite
                else "それはつらいね|That must be hard."
            )
        if (
            scene == "support"
            and re.search(r"けんか|喧嘩|ケンカ", source)
            and not re.search(r"[？?]", source)
        ):
            return (
                "それは大変でしたね|That sounds tough.\nよかったらお話を聞きますよ|I'm here if you'd like to talk."
                if polite
                else "それはきついね|That's rough.\n話したかったら聞くよ|I'm here if you want to talk."
            )
        if scene == "support" and polite:
            return "話してくれてありがとうございます|Thank you for telling me."
        if scene == "privacy" and not polite:
            return "それは秘密だよ|That's a secret."
        if re.search(r"^(?:初めまして|はじめまして)", source):
            return "こちらこそ！|Likewise!"
    if (
        scene == "neutral"
        and reply == "zh"
        and re.search(r"(?:玩什么(?:游戏)?好|什么游戏好|玩点啥)[呢啊呀？?。]*$", source)
    ):
        return "要不要试试合作游戏？|Want to try a co-op game?\n找个轻松点的吧。|Let's find something relaxing."
    if scene == "apology" and reply == "zh" and re.search(r"我来晚了|我迟到了", source):
        return "没关系！|No worries!\n你来了就好。|I'm glad you made it."
    if scene == "frustration" and reply == "ko" and "ㅋㅋ" in source and style != "polite":
        return "아, 진짜 답답하겠다|Ugh, that must be frustrating."
    if scene == "privacy" and re.search(
        r"本名|住所|何歳|住|살아|몇 살|几岁|dónde vives|où habites", source, re.I
    ):
        return _QUICK[reply][scene]
    if scene == "support" and not re.search(
        r"ない|なく|じゃない|no estoy|pas triste|않|没|不难", source
    ):
        return _QUICK[reply][scene]
    if scene in ("space", "boundary", "farewell", "flirt"):
        return ""
    if re.fullmatch(
        r"(?:こんにちは|やっほー|안녕하세요|你好|hola|salut|bonjour)[!！。\s]*", source, re.I
    ):
        scene = "greeting"
    elif re.search(r"ありがとうございます|ありがとうございました|감사합니다|谢谢你", source):
        scene = "thanks"
    elif not japanese_register(source, style) and re.search(
        r"何時(?:が|に|から|なら)|いつがいい|都合.+いい", source
    ):
        scene = "schedule"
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
