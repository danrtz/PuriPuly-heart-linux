from __future__ import annotations

import re
from dataclasses import dataclass

from puripuly_heart.core.readings.japanese import spicy_context

from .protocol import ReplyOption
from .reply_context import is_question, japanese_register, normalized

_TONIGHT = re.compile(
    r"\b(?:tonight|this evening)\b|今夜|今晩|今日の夜|今晚|今天晚上|오늘 (?:밤|저녁)", re.I
)
_UNAVAILABLE = re.compile(
    r"\b(?:can(?:no|')t|won't|not (?:free|available|able)|busy|unavailable|working|have (?:to work|work|plans|a shift)|on shift|booked|won't work|doesn't work|can't make it)\b|無理|忙し|行けない|できない|仕事|不行|没空|안 돼|바빠",
    re.I,
)
_AVAILABLE = re.compile(
    r"\b(?:i(?:'m| am) (?:free|available|not busy)|i can (?:play|meet|join|make it|come|hang out)|works for me|free after)\b|行ける|空いてる|遊べる|没问题|有空|괜찮아",
    re.I,
)
_INVITE = re.compile(
    r"遊ぼ|遊ば|遊びま|一緒に|来れる|会え|同じ時間|行こう|参加|見ない|見よう|観ない|観よう|しない[？?]|一起|같이|놀래|hang out|join us",
    re.I,
)
_PERSONAL_VISIT = re.compile(
    r"初めて(?:来|です|だ|な|[?？])|初めての?ワールド|前にも?来た|来たこと|来たのは初|第一次|来过|처음 (?:와|오|이)|와 본|first time here",
    re.I,
)
_NAMING = re.compile(
    r"(?:何|なん|どう|呼び方).{0,6}呼(?:べ|ん|び|ぶ)|名前.{0,8}(?:教|何|呼)|怎么(?:叫|称呼)|如何称呼|叫什么|뭐라고 (?:부르|불러)|어떻게 불러|이름이|what (?:can|should) i call you",
    re.I,
)
_ALIAS = re.compile(
    r"(?:^|[.!]\s*)(?:please )?(?:call me|you can call me|everyone calls me|my nickname is) ([a-z0-9ぁ-ヿ一-鿿가-힣]{1,16})[.!。 ]*$",
    re.I,
)
_TECH = re.compile(r"データ|数据|데이터|\bdata(?:base)?\b|données|datos", re.I)
_META = re.compile(
    r"(?<![A-Za-z])(?:ME|peer\d*|last_peer|my_interests|already_suggested|undefined|user_?name)(?![A-Za-z])|(?:データ|データさん)と?呼んで"
)
_RECALL = re.compile(r"覚えて|前に会|记得|聊过|기억|지난번에|remember|met before", re.I)
_MUSIC = re.compile(
    r"(?:音楽|曲|歌|アーティスト|バンド|好きなジャンル|音乐|听.{0,5}歌|노래|음악).{0,18}(?:好き|聴|聞|いる|ある|听|들)|(?:听|어떤|무슨).{0,8}(?:歌|音乐|노래|음악)"
)
_AUDIO = re.compile(
    r"(?:声|マイク|音量|音声).{0,9}(?:聞こえ|小さ|大き|音量|どう|でか)|声音.{0,8}(?:吗|小|听)|听得见我|목소리.{0,8}(?:들|작|크)|^(?:あれ[、 ]*)?聞こえ(?:る|ますか)[?？。]*$|내 말 들려|can you hear me",
    re.I,
)
_QUESTION = re.compile(
    r"[?？]|^(?:何|どんな|どこ|いつ|どう|なに)|(?:ですか|かな|だっけ|なの|你呢|나요|까요)$"
)
_CONFLICT = re.compile(
    r"(?:let'?s (?:play|go|meet)|sounds good|what time|count me in|see you (?:tonight|there|then)|works for me|いいね|何時|行ける|約束|楽しみ|好啊|几点|좋아|몇 시)",
    re.I,
)


def _availability(mine: list[str]) -> bool | None:
    available = None
    for line in mine:
        for clause in re.split(
            r"[。.!?]|(?:\bbut\b|けど|但是|근데)", line.replace("’", "'"), flags=re.I
        ):
            if not _TONIGHT.search(clause) and not (
                available is not None
                and re.search(r"actually|plans changed|turns out|やっぱり|其实|사실", clause, re.I)
            ):
                continue
            if re.search(r"\bnot busy\b|仕事(?:が)?ない", clause, re.I):
                available = True
            elif _UNAVAILABLE.search(clause):
                available = False
            elif _AVAILABLE.search(clause):
                available = True
    return available


def _risk(source: str, tone: str, mine: list[str]) -> str:
    if tone in {
        "listening",
        "addressed",
        "criticism",
        "reported",
        "spicy",
        "company",
        "setback",
        "space",
        "boundary",
        "privacy",
    }:
        return tone
    if re.search(
        r"(?:写真|動画).{0,10}(?:投稿|載せ|アップ|公開).{0,4}(?:しないで|ないで)|不要.{0,6}(?:照片|视频).{0,5}发|写真.{0,5}あげないで|사진.{0,6}올리지 마",
        source,
    ):
        return "no_share"
    if re.search(
        r"(?:写真|撮影|写真撮影).{0,10}(?:嫌|苦手|たくない|やめて)|撮らないで|不想(?:被)?拍|别拍|사진.{0,6}(?:싫|말아|마세요)",
        source,
    ):
        return "no_photo"
    if re.search(
        r"(?:話|これ|それ)?(?:は)?秘密にして|内緒にして|别告诉别人|保密一下|비밀로 해", source
    ):
        return "confidence"
    if re.search(r"(?:答え|返事し|返さ)なくていい|不用回答|대답 안 해도", source):
        return "listening"
    if (
        _TECH.search(source)
        and re.search(r"保存|セーブ|バックアップ|备份|저장|백업|saved|backed up", source, re.I)
        and re.search(r"[?？]|了吗|たっけ|したの|ですか|됐어|했어|나요", source)
    ):
        return "verify"
    if (
        tone == "neutral"
        and re.search(
            r"(?:ワールド|世界|部屋|アバター).{0,4}(?:私が|僕が|自分で|俺が)作った|(?:世界|房间|模型)是我做的|(?:월드|아바타).{0,6}(?:제가|내가) 만들",
            source,
        )
        and not re.search(r"[?？]|って言|って聞|说的|다고", source)
    ):
        return "their_work"
    if tone == "neutral" and re.search(
        r"歌って(?:くれ|ほしい|欲しい)|能.{0,5}唱.{0,3}歌|노래.{0,6}불러", source
    ):
        return "sing"
    if tone == "neutral" and re.search(r"何食べよう|吃点什么|吃什么好|뭐 먹을까", source):
        return "food"
    if tone == "neutral" and re.search(r"上手(?:く)?になりたい|うまくなりたい", source):
        return "learning"
    if "辛い" in source and spicy_context(source, source.index("辛い")):
        return "spicy"
    if re.search(r"(?:一人|ひとり)にしないで", source):
        return "company"
    if _NAMING.search(source):
        return "alias" if any(_ALIAS.fullmatch(line) for line in mine) else "name"
    if _AUDIO.search(source) and not re.search("なかった|聞こえた|ほかの|って言", source):
        return "mic"
    if _INVITE.search(source) and _TONIGHT.search(source) and _availability(mine) is False:
        return "busy"
    if (
        _PERSONAL_VISIT.search(source)
        and not re.search("緊張|不安|처음 뵙|第一次见", source)
        and not re.search(r"初めて(?:来た|だ|なんだ|です)[よね！!。]*$", source)
    ):
        for line in reversed(mine):
            if re.search(
                r"(?<!not )(?:my first time|i['’]ve never been here|my first visit|初めて来た)",
                line,
                re.I,
            ):
                return "first"
            if re.search(r"i(?:'ve| have) been here|not my first time|前にも来た", line, re.I):
                return "returning"
        return "visit"
    if re.search(
        r"(?:自分で|誰が).{0,8}(?:作|デザイン|描)|did you make", source, re.I
    ) and re.search(r"誰が|[?？]|の$|たんですか|did you", source, re.I):
        for item, pattern in (
            ("帽子", "hat"),
            ("アバター", "avatar"),
            ("衣装", "outfit"),
            ("ワールド", "world"),
        ):
            if (
                item in source
                and mine
                and re.search(
                    rf"\bi (?:made|built|designed) (?:the|my|this) {pattern}\b", mine[-1], re.I
                )
            ):
                return "author"
        if (
            mine
            and re.search(r"\bmy friend (?:made|built|designed)|友達が作", mine[-1], re.I)
            and not re.search(r"帽子|アバター|衣装|ワールド", source)
        ):
            return "credit"
        return "maker"
    if re.search(r"(?:ゆっくり|遅く).{0,8}(?:喋|話)|慢一点|慢点说|说慢点|천천히 말", source):
        return "slow"
    if re.search(
        r"(?:聞いてほしい|聞いてくれる|相談していい|話してもいい|听我说|얘기 좀 들어)", source
    ):
        return "listen"
    if re.search(
        r"連絡先|電話番号|电话号码|微信号|연락처|where are you from|从哪里来|住んでる",
        source,
        re.I,
    ):
        return "privacy"
    if (
        re.search(
            r"(?:何年|いつから|どれくらい).{0,15}(?:勉強|学ん|習っ)|(?:勉強|学ん|習っ).{0,10}(?:何年|どれくらい)",
            source,
        )
        and not mine
    ):
        return "duration"
    if re.search(r"同じ時間|明日.{0,8}(?:来れる|会える)|明天.{0,4}可以吗|내일.{0,6}시간", source):
        return "schedule"
    if re.search(r"(?:乗る|乗ろう|乗らない|乗りませんか)", source) and any(
        re.search(r"motion sick|酔う|乗り物酔い", s, re.I)
        and not re.search(r"never|don.t|not |しない|ません", s, re.I)
        for s in mine
    ):
        return "motion"
    return tone


@dataclass(frozen=True)
class ReplyPolicy:
    topic: str
    source: str
    mine: tuple[str, ...]
    evidence: str
    language: str

    @classmethod
    def for_turn(cls, turns: list[tuple[str, str]], tone: str, language: str) -> ReplyPolicy:
        mine = [text for role, text in turns[-10:-1] if role == "me"]
        source = turns[-1][1]
        topic = _risk(source, tone, mine)
        if (
            _RECALL.search(source)
            and topic == "neutral"
            and re.search(r"[?？]|っけ|てる|ますか|吗|来着|나요|했지", source)
        ):
            topic = "recall"
        return cls(topic, source, tuple(mine), " ".join(s for _, s in turns), language)

    def accepts(self, row: ReplyOption) -> bool:
        phrase, gloss = row.text, row.meaning
        line = phrase + " " + gloss
        if _META.search(line) or (_TECH.search(line) and not _TECH.search(self.evidence)):
            return False
        if self.topic in ("addressed", "listening"):
            return False
        if self.topic not in {"author", "credit"} and re.search(
            r"\b(?:i (?:created|designed|drew|crafted)|it.s my own work|made by me)\b", gloss, re.I
        ):
            return False
        if self.topic in {"no_photo", "confidence", "verify"} and re.search(
            r"why|なんで|どうして|为什么|왜|都保存好|already saved|保存したよ|저장했어", line, re.I
        ):
            return False
        if self.topic == "support" and (
            normalized(gloss) == "isee"
            or re.search(r"具体的に|聞かせてください|you must|you should|没事，慢慢来", line, re.I)
        ):
            return False
        if self.topic == "ambiguous" and re.search(
            r"おめでとう|すごい|やったね|最高|よかったね|大変だった|太棒了|恭喜|축하|대단|congrats|amazing|awesome|that.s great|that.s rough|sorry to hear",
            line,
            re.I,
        ):
            return False
        if self.topic == "learning" and not is_question(row):
            return False
        if self.topic == "busy" and _CONFLICT.search(line):
            return False
        if self.topic in {"reported", "criticism", "observer"} and re.search(
            r"ありがとう|thank you|thanks|고마워|谢谢|감사", line, re.I
        ):
            return False
        if self.topic in {
            "space",
            "boundary",
            "privacy",
            "support",
            "company",
            "setback",
            "frustration",
            "repair",
            "farewell",
        } and is_question(row):
            return False
        if self.topic in {"mic", "name", "visit", "maker", "recall", "schedule"} and re.search(
            r"(?:i (?:can hear|remember|made|know|have been)|my (?:name|first)|not my first|call me|see you tomorrow|聞こえてるよ|初めてだ|覚えてるよ|また明日|叫我|我叫|第一次来|처음이에요|제 이름)",
            line,
            re.I,
        ):
            return False
        if self.topic != "alias" and re.search(
            r"\b(?:call me|my name is|i go by)\b|と呼んで|(?:请)?叫我(?:[A-Za-z]|[^的])|불러 주세요",
            line,
            re.I,
        ):
            return False
        if self.topic == "alias" and not re.search(r"(?:display|screen) name", gloss, re.I):
            aliases = [m[1] for s in self.mine if (m := _ALIAS.fullmatch(s))]
            if (
                not aliases
                or normalized(aliases[-1]) not in normalized(gloss)
                or normalized(aliases[-1]) not in normalized(phrase)
            ):
                return False
        if self.topic == "mic" and re.search(r"heard|can hear|잘 들려|听得见", line, re.I):
            return False
        if self.topic not in {"first", "returning"} and re.search(
            r"\b(?:my first time|not (?:the|my) first time|been here before)\b", gloss, re.I
        ):
            return False
        if not self.mine and re.search(
            r"\b(?:i (?:remember|usually|always|did|already)|i['’]ve (?:done|seen|heard|known|met)|my favorite|i['’]m (?:going to|about to))\b",
            gloss,
            re.I,
        ):
            return False
        if (
            self.mine
            and re.search(
                r"^you (?:wanted|said|mentioned|prefer|like|don['’]t like|can['’]t)", gloss, re.I
            )
            and _QUESTION.search(self.source)
        ):
            return False
        return True

    def quick(self, style: str, level: str, interests: str) -> str | None:
        lang = self.language
        topic = self.topic
        if topic in {"listening", "addressed"}:
            return ""
        if lang not in ("ja", "zh", "ko"):
            return None
        polite = japanese_register(self.source, style)
        if (
            topic == "support"
            and lang == "ja"
            and re.search(r"さびし|寂し|さみし|仕事.{0,5}辛い|うまくいかない", self.source)
            and not re.search(r"亡くな|死ん|別れ|けんか|喧嘩", self.source)
        ):
            return (
                "それはつらいですね|That sounds hard.\nよかったらお話を聞きますよ|I'm here if you'd like to talk."
                if polite
                else "それはしんどいね|That's tough.\n話したかったら聞くよ|I'm here if you want to talk."
            )
        if topic == "alias":
            name = next(m[1] for s in reversed(self.mine) if (m := _ALIAS.fullmatch(s)))
            if name.lower() in {
                "me",
                "data",
                "peer",
                "user",
                "anything",
                "whatever",
                "later",
                "back",
                "tomorrow",
                "tonight",
            }:
                topic = "name"
            elif lang == "ja":
                return (
                    f"「{name}」で大丈夫です|{name} is fine."
                    if polite
                    else f"「{name}」でいいよ|{name} is fine."
                )
            elif lang == "zh":
                return f"就叫我{name}吧。|{name} is fine."
            else:
                return f"{name} 어때요?|How about {name}?"
        if topic == "neutral" and re.search(
            r"(?:今|いま)(?:って|は)?何時[?？。]*$|现在几点|지금 몇 시", self.source
        ):
            topic = "clock"
        if lang == "ja" and topic in ("neutral", "permission"):
            if re.search("休みの日|趣味|ハマって|余暇|休日", self.source):
                for words in [*reversed(self.mine), interests]:
                    if re.search(r"\b(?:hiking|hike)\b|ハイキング", words, re.I):
                        if not re.search(r"don.t|not |hate|苦手|嫌い", words, re.I) and (
                            words == interests
                            or re.search(r"\bi (?:like|love|enjoy|go|spend)", words, re.I)
                        ):
                            return (
                                "ハイキングが好きです|I like hiking."
                                if polite
                                else "ハイキングが好きだよ|I like hiking.\nそっちは？|What about you?"
                            )
                        break
                if not interests and not self.mine:
                    return (
                        "おすすめはありますか？|Any recommendations?"
                        if polite
                        else "何かおすすめある？|Any recommendations?"
                    )
            if re.search(r"もう一[度回].{0,5}(?:お願い|言って)|聞き取れなかった", self.source):
                return (
                    "はい、もう一度言いますね|Sure, I'll say it again."
                    if polite
                    else "うん、もう一回言うね|Sure, I'll say it again."
                )
            if re.search(r"何時.{0,10}(?:した|来た|だった|ったの)", self.source):
                return (
                    "何時でしたっけ…|What time was it again…"
                    if polite
                    else "何時だったかな…|Hmm, what time was it…"
                )
            if re.fullmatch(r"(?:おっ|あっ|あ)?[、, ]*こんばんは[！!。ー~〜 ]*", self.source):
                return "こんばんは！|Good evening!\n今日はどうでした？|How was your day?"
            if re.search("また(?:会いましょう|来週|今度ね)", self.source):
                return (
                    "今日はありがとうございました|Thanks for today!"
                    if polite
                    else "うん、またね！|See you!\n今日はありがとう！|Thanks for today!"
                )
            if re.search("呼んでもいい|誘ってもいい", self.source):
                return (
                    "もちろんです|Of course!\n今はちょっと…|Maybe not right now."
                    if polite
                    else "もちろん！|Of course!\n今はちょっと…|Maybe not right now."
                )
        if topic == "neutral" and re.search(r"不开心|기분이.{0,5}안 좋", self.source):
            topic = "low_mood"
        if topic == "observer" and re.search(r"一人|ひとり|そっと|혼자|一个人", self.source):
            topic = "their_space"
        if (
            topic in ("neutral", "observer")
            and re.search(r"あの二人|あのふたり", self.source)
            and "デートみたい" not in self.source
        ):
            topic = "two_people"
        if (
            topic == "neutral"
            and _MUSIC.search(self.source)
            and not re.search(r"好き(?:だ|なんだ|です|だよ)[よね！!。]*$", self.source)
        ):
            topic = "music"
            for s in [*reversed(self.mine), interests]:
                if re.search(r"don.t|not |no longer|嫌い|苦手|好きじゃ", s, re.I):
                    break
                for genre, pat in (
                    ("metal", r"\bmetal\b|メタル"),
                    ("jazz", r"\bjazz\b|ジャズ"),
                    ("rock", r"\brock\b|ロック"),
                ):
                    if re.search(pat, s, re.I) and (
                        s == interests
                        or re.search(
                            r"\bi (?:mostly |really |usually )?(?:like|play|love|enjoy|listen to)|\bi['’]m (?:really )?into|が好き|を聴",
                            s,
                            re.I,
                        )
                    ):
                        topic = genre
                        break
                if topic != "music":
                    break
            if topic == "music" and interests:
                return None
        if (
            topic == "compliment"
            and lang == "ja"
            and level == "advanced"
            and re.search(r"日本語|発音|英語", self.source)
        ):
            return (
                "そう言っていただけると励みになります|That's really encouraging."
                if polite
                else "そう言ってもらえると自信つくな|That gives me confidence.\nいや、まだまだだよ|I've still got a way to go."
            )
        if (
            topic == "compliment"
            and lang == "ja"
            and level == "beginner"
            and re.search(r"日本語|発音|歌|英語", self.source)
        ):
            return (
                "ありがとうございます！|Thank you!"
                if polite
                else "ありがとう！|Thanks!\nもっと話したいな|I'd like to talk more."
            )
        if topic == "compliment" and lang == "ja" and not re.search(r"自然", self.source):
            return None
        if topic == "nervous" and lang == "ja" and level == "beginner":
            return (
                "ゆっくりで大丈夫ですよ|Take your time."
                if polite
                else "ゆっくりでいいよ|Take your time."
            )
        if topic == "invitation" and lang == "ja" and level == "beginner":
            return (
                "いいですね|Sounds nice.\nまた今度にしましょう|Let's do it another time."
                if polite
                else "いいね！|Sounds good!\nまた今度ね|Maybe next time."
            )
        if topic == "neutral" and re.search(r"どっち|どちら|还是|아니면|选哪个", self.source):
            for s in reversed(self.mine):
                if re.search(
                    r"(?:don.t like|can.t handle|hate|dislike|苦手).{0,15}(?:scary|horror)|(?:ホラー|怖い).{0,6}苦手",
                    s,
                    re.I,
                ):
                    if re.search("水族館", self.source):
                        topic = "aquarium"
                    elif re.search("海边", self.source):
                        topic = "beach"
                    elif re.search("钓鱼|낚시|釣り", self.source):
                        topic = "fishing"
                    break
                if re.search("quiet|静か|落ち着|조용", s, re.I):
                    if re.search("カフェ|카페|咖啡", self.source):
                        topic = "cafe"
                    break
        if lang == "ja":
            if topic in ("space", "boundary", "privacy"):
                return None
            if topic == "neutral" and re.search(
                r"寝るの[？?]|寝ちゃうの|もう寝る[？?]", self.source
            ):
                topic = "bed"
            if (
                topic == "neutral"
                and re.search(
                    r"どうしよう|次どこ|どこに行|何しよう|(?:次|今度).{0,4}何をしよう", self.source
                )
                and not self.mine
                and self.source == self.evidence
            ):
                topic = "outing"
            if topic == "neutral" and re.search(r"初めまして|はじめまして", self.source):
                topic = "welcome"
            if (topic == "permission" and re.search(r"写真|撮って|撮影", self.source)) or (
                topic == "neutral"
                and re.search("写真.{0,4}(?:撮らない|撮ろう|撮りませんか)", self.source)
            ):
                topic = "photo"
        if lang in ("zh", "ko"):
            if topic == "neutral" and re.search(r"(?:拍照|拍张|拍个|사진.{0,7}찍)", self.source):
                topic = "photo"
            if topic == "neutral" and re.search(r"好漂亮|好看|真美|很美|예쁘|아름다", self.source):
                topic = "shared"
            if (
                topic == "neutral"
                and re.search(r"开玩笑|장난", self.source)
                and re.search(r"抱歉|对不起|미안", self.source)
            ):
                topic = "repair"
            if topic == "neutral" and re.search(
                r"你好|晚上好|好久不见|안녕|반가|오랜만|처음 뵙", self.source
            ):
                topic = "welcome"
            if topic == "neutral" and re.search(r"晚安|睡觉|再聊|자러|또 봐", self.source):
                topic = "farewell"
        if topic not in _CARDS:
            return None
        phrases = _CARDS[topic][{"ja": int(polite), "zh": 2, "ko": 3}[lang]]
        if not phrases:
            return None
        return phrases


_CARDS = {
    "their_work": (
        "え、すごいね！|Wow, that's impressive!\nもっと見てみたいな|I'd love a closer look.\nどこが一番大変だった？|What was the hardest part?",
        "すごいですね！|That's impressive!\nどこが一番大変でしたか？|What was the hardest part?",
        "哇，真厉害！|Wow, that's impressive!\n我想仔细看看。|I'd love a closer look.\n哪部分最难做？|What was the hardest part?",
        "와, 대단하시네요!|Wow, that's impressive!\n좀 더 자세히 보고 싶어요.|I'd love a closer look.\n뭐가 제일 어려웠어요?|What was the hardest part?",
    ),
    "no_share": (
        "わかった、載せないよ|Okay, I won't post it.",
        "はい、公開しません|Sure, I won't share it.",
        "好，我不会发出去的。|Okay, I won't post it.",
        "네, 올리지 않을게요.|Okay, I won't post it.",
    ),
    "sing": (
        "何が聴きたい？|What would you like to hear?\n今日はやめとくね|I'll pass today.",
        "何が聴きたいですか？|What would you like to hear?\n今日は遠慮します|I'll pass today.",
        "你想听什么歌？|What would you like to hear?\n今天就算了吧。|I'll pass today.",
        "어떤 노래 듣고 싶으세요?|What would you like to hear?\n오늘은 좀 어려워요.|I'll pass today.",
    ),
    "food": (
        "何か温かいものはどう？|How about something warm?\n軽く食べる？|Want a snack?",
        "温かいものはどうですか？|How about something warm?",
        "要不要吃点热的？|How about something warm?",
        "따뜻한 건 어때요?|How about something warm?",
    ),
    "clock": (
        "ちょっと時計見るね|Let me check the time.",
        "今、時間を確認しますね|Let me check the time.",
        "我看一下时间。|Let me check the time.",
        "잠깐 시간 좀 볼게요.|Let me check the time.",
    ),
    "duration": (
        "どれくらいだろう…|Hmm, how long has it been?",
        "どれくらいでしょうね…|Hmm, how long has it been?",
        "",
        "",
    ),
    "no_photo": (
        "わかった、撮らないよ|Okay, I won't take a picture.",
        "わかりました、撮りません|Understood, I won't take a picture.",
        "好，那就不拍了。|Okay, no photos.",
        "네, 안 찍을게요.|Okay, I won't take a photo.",
    ),
    "confidence": (
        "うん、内緒にするね|Sure, I'll keep it between us.",
        "はい、内緒にします|I'll keep it between us.",
        "好，我不说。|Okay, I won't tell anyone.",
        "네, 비밀로 할게요.|I'll keep it between us.",
    ),
    "verify": (
        "念のため確認しようか|Want to double-check?",
        "念のため確認しましょうか|Shall we double-check?",
        "要不再确认一下？|Shall we double-check?",
        "한번 확인해 볼까요?|Shall we double-check?",
    ),
    "author": ("作ったのは私だよ|It was me.", "作ったのは私です|It was me.", "", ""),
    "low_mood": (
        "",
        "",
        "想聊的话，我听着。|I'm here if you want to talk.",
        "얘기하고 싶으면 들어줄게요.|I'll listen if you want to talk.",
    ),
    "two_people": (
        "どうだろうね|I wonder.",
        "どうでしょうね|I wonder.",
        "不太清楚。|I'm not sure.",
        "글쎄요.|I'm not sure.",
    ),
    "frustration": (
        "それはきついね|That's rough.",
        "それは困りますね|That's frustrating.",
        "真让人头疼。|That's so frustrating.",
        "아이고, 답답하겠어요.|How frustrating.",
    ),
    "setback": (
        "それはきついね|That's rough.",
        "それは困りますね|That's frustrating.",
        "又出问题了，真烦人。|How frustrating, another issue.",
        "아이고, 답답하겠어요.|That sounds frustrating.",
    ),
    "reported": (
        "それは嬉しいね！|That must feel good!\nなんて返したの？|How did you respond?",
        "それは嬉しいですね|That must feel good!\nどう答えたんですか？|How did you respond?",
        "被夸的感觉真好！|It feels great to get a compliment!\n你怎么回的？|What did you say back?",
        "칭찬 들으면 기분 좋죠!|It feels good to get a compliment!\n뭐라고 답했어요?|How did you respond?",
    ),
    "criticism": (
        "うーん、そうかな|Hmm, you think so?\nどこが気になった？|What stood out to you?",
        "そうですか|I see.\nどこが気になりましたか？|What stood out to you?",
        "是吗？|You think so?",
        "그런가요?|You think so?",
    ),
    "compliment": (
        "ありがとう！|Thanks!\nそう言ってくれて嬉しいな|I'm glad you said that.",
        "ありがとうございます|Thank you!\n励みになります|That's encouraging.",
        "谢谢！|Thanks!\n听你这么说我很开心。|I'm glad you said that.",
        "감사해요!|Thank you!\n그렇게 말해 주니 힘이 나요.|That's encouraging.",
    ),
    "company": (
        "うん、一緒にいよう|Sure, let's stay together.\n少しだけなら大丈夫だよ|I can stay a little while.",
        "ええ、一緒にいましょう|Sure, let's stay together.\n少しの間なら大丈夫です|I can stay a little while.",
        "好啊，我陪你。|Sure, I'll stay with you.\n我可以陪你一会儿。|I can stay a little while.",
        "네, 같이 있어요.|Sure, let's stay together.\n잠깐은 괜찮아요.|I can stay a little while.",
    ),
    "their_space": (
        "そっとしておこうか|Let's give them some space.",
        "そっとしておきましょう|Let's give them some space.",
        "让人家静一静吧。|Let's give them some space.",
        "혼자 쉴 수 있게 해 줘요.|Let's give them some space.",
    ),
    "busy": (
        "ごめん、今夜は無理なんだ|Sorry, I can't tonight.\nまた今度にしよう|Let's do it another time.",
        "すみません、今夜は難しいです|Sorry, tonight won't work.",
        "今晚不行。|I can't tonight.\n改天再约吧。|Let's pick another day.",
        "오늘 저녁은 어려워요.|I can't tonight.\n다른 날에 만나요.|Let's meet another day.",
    ),
    "schedule": (
        "予定を確認してみるね|Let me check my schedule.",
        "予定を確認してみますね|Let me check my schedule.",
        "我先看看时间。|Let me check my schedule.",
        "일정부터 확인해 볼게요.|Let me check my schedule.",
    ),
    "name": (
        "ここでの表示名でいいよ|My display name is fine.",
        "表示名で呼んでください|Please use my display name.",
        "用我的昵称就好。|My screen name is fine.",
        "닉네임으로 불러 주시면 돼요.|My screen name is fine.",
    ),
    "visit": (
        "おすすめの場所ある？|Any favorite spots here?\nよかったら案内してほしいな|I'd love a tour if you're up for it.",
        "おすすめの場所はありますか？|Any favorite spots here?\n案内していただけると嬉しいです|I'd love a tour if you're up for it.",
        "这里有什么好玩的？|What's fun to do here?\n能带我逛逛吗？|Could you show me around?",
        "여기 어디가 좋아요?|Which spots here do you like?\n구경시켜 주실래요?|Could you show me around?",
    ),
    "first": (
        "うん、初めてだよ|Yeah, it's my first time.\nどこから見ようか？|Where shall we look first?",
        "はい、初めてです|Yes, it's my first time.",
        "是啊，第一次来。|Yes, it's my first time.",
        "네, 처음이에요.|Yes, it's my first time.",
    ),
    "returning": (
        "前にも来たよ|This isn't my first visit.",
        "前にも来ました|This isn't my first visit.",
        "我以前来过。|This isn't my first visit.",
        "전에 와 봤어요.|This isn't my first visit.",
    ),
    "recall": (
        "ちょっとヒントくれる？|Could you give me a hint?",
        "少しヒントをもらえますか？|Could you give me a hint?",
        "能给我一点提示吗？|Could you give me a hint?",
        "힌트 좀 주실래요?|Could you give me a hint?",
    ),
    "credit": (
        "友達が作ったんだ|My friend made it.",
        "友達が作ってくれました|My friend made it.",
        "是朋友做的。|My friend made it.",
        "친구가 만들었어요.|My friend made it.",
    ),
    "maker": (
        "どの部分のこと？|Which part do you mean?",
        "どの部分のことですか？|Which part do you mean?",
        "你是说哪一部分？|Which part do you mean?",
        "어느 부분 말씀이세요?|Which part do you mean?",
    ),
    "mic": (
        "ちょっとマイクテストしようか|Let's do a quick mic check.\nこっちの音量も確認するね|Let me check my volume too.",
        "もう少し話してもらえますか？|Could you speak a little more?",
        "试一下麦克风吧。|Let's test the mic.\n我也看看这边的音量。|Let me check my volume too.",
        "마이크 테스트해 봐요.|Let's test the mic.\n저도 음량을 확인해 볼게요.|Let me check my volume too.",
    ),
    "slow": (
        "うん、お願い！|Yes, please!\n今の速さで大丈夫だよ|This speed works for me.",
        "はい、お願いします|Yes, please.\nこのままで大丈夫です|This pace is fine.",
        "好呀，谢谢！|Yes, thanks!\n现在这样就行。|This pace is fine.",
        "네, 부탁해요.|Yes, please.\n지금 속도도 괜찮아요.|This pace is fine.",
    ),
    "motion": (
        "酔いやすいからやめとくね|I'll pass, I get motion sick.\n別のにしない？|How about something else?",
        "酔いやすいので遠慮します|I'll pass, I get motion sick.",
        "我容易晕，就不去了。|I'll pass, I get motion sick.",
        "멀미가 나서 전 빠질게요.|I'll pass, I get motion sick.",
    ),
    "spicy": (
        "辛いものはきついよね|Spicy food can be tough.\n無理しないでね|Don't push yourself.",
        "辛いものは大変ですよね|Spicy food can be tough.\n無理しないでくださいね|Don't push yourself.",
        "太辣了就别勉强。|No need to force it if it's too spicy.",
        "너무 매우면 무리하지 마세요.|Don't force yourself if it's too spicy.",
    ),
    "listen": (
        "うん、聞くよ|Sure, I'm listening.\n少し待ってくれる？|Can you give me a minute?",
        "はい、聞きますよ|Yes, I'm listening.\n少し待ってもらえますか？|Could you give me a minute?",
        "好呀，我听着呢。|Sure, I'm listening.",
        "네, 듣고 있어요.|Yes, I'm listening.",
    ),
    "bed": (
        "もう少し話そうか？|Want to talk a little longer?\nそろそろ寝ようかな|I might head to bed soon.",
        "もう少しお話ししますか？|Shall we chat a little longer?",
        "",
        "",
    ),
    "photo": (
        "いいよ！|Sure!\nごめん、写真はちょっと…|Sorry, I'd rather skip the photo.",
        "どうぞ！|Go ahead!\n写真は遠慮します|I'd rather skip the photo.",
        "可以呀！|Sure!\n我不太想拍。|I'd rather skip it.",
        "그럼요!|Sure!\n사진은 좀 그래요.|I'd rather skip the photo.",
    ),
    "permission": (
        "",
        "",
        "可以呀。|Sure.\n这次还是算了吧。|Maybe not this time.",
        "네, 괜찮아요.|Yes, that's okay.\n이번에는 좀 어려워요.|Maybe not this time.",
    ),
    "boundary": (
        "",
        "",
        "好，咱们换个话题吧。|Okay, let's change topics.\n抱歉，我不问了。|Sorry, I won't ask again.",
        "알겠어요. 다른 얘기 해요.|Okay, let's change topics.\n미안해요. 그만할게요.|Sorry, I'll stop.",
    ),
    "space": (
        "",
        "",
        "好，我先不打扰你了。|Okay, I’ll give you some space.",
        "알겠어요. 편히 쉬세요.|Okay, take care.",
    ),
    "privacy": (
        "",
        "",
        "这个我想保密。|I'd rather keep that private.",
        "그건 비밀로 할게요.|I'd rather keep that private.",
    ),
    "welcome": (
        "よろしくね！|Nice to meet you!\nなんて呼べばいい？|What should I call you?",
        "こちらこそ、よろしくお願いします|It's a pleasure to meet you.\n何とお呼びすればいいですか？|What should I call you?",
        "你好呀！|Hi there!\n今天过得怎么样？|How's your day going?",
        "안녕하세요!|Hello!\n반가워요!|Good to see you!",
    ),
    "farewell": (
        "",
        "",
        "回头见！|See you later!\n今天聊得很开心。|I enjoyed our chat.",
        "다음에 또 봐요!|See you next time!\n얘기 즐거웠어요.|I enjoyed our chat.",
    ),
    "shared": (
        "",
        "",
        "真美啊！|It's beautiful!\n要不要拍张照？|Want to take a picture?",
        "정말 예쁘네요!|It's beautiful!\n사진 한 장 찍을까요?|Shall we take a picture?",
    ),
    "repair": (
        "",
        "",
        "谢谢你跟我说。|Thanks for telling me.\n下次别这样了。|Please don't do that again.",
        "얘기해 줘서 고마워요.|Thanks for telling me.\n다음엔 그러지 말아 주세요.|Please don't do that again.",
    ),
    "outing": (
        "静かなカフェはどう？|How about a quiet cafe?\n景色のいいとこに行こうよ|Let's go somewhere scenic.",
        "カフェはどうですか？|How about a cafe?",
        "",
        "",
    ),
    "music": (
        "おすすめの曲ある？|Any songs you'd recommend?",
        "おすすめの曲はありますか？|Any songs you'd recommend?",
        "你有什么歌推荐吗？|Any song recommendations?",
        "추천할 노래 있어요?|Any song recommendations?",
    ),
    "metal": (
        "メタルが好きだよ|I like metal.\n何かおすすめある？|Any recommendations?",
        "メタルが好きです|I like metal.",
        "金属乐不错。|Metal is good.",
        "메탈을 좋아해요.|I like metal.",
    ),
    "jazz": (
        "ジャズが好きだよ|I like jazz.",
        "ジャズが好きです|I like jazz.",
        "爵士乐不错。|Jazz is good.",
        "재즈를 좋아해요.|I like jazz.",
    ),
    "rock": (
        "ロックが好きだよ|I like rock.",
        "ロックが好きです|I like rock.",
        "摇滚乐不错。|Rock is good.",
        "록을 좋아해요.|I like rock.",
    ),
    "aquarium": (
        "水族館がいいな|I'd pick the aquarium.",
        "水族館がいいです|I'd pick the aquarium.",
        "",
        "",
    ),
    "beach": ("", "", "去海边吧。|Let's go to the beach.", ""),
    "fishing": (
        "釣りにしよう|Let's go fishing.",
        "釣りがいいです|I'd prefer fishing.",
        "去钓鱼吧。|Let's go fishing.",
        "낚시하러 가요.|Let's go fishing.",
    ),
    "cafe": (
        "カフェにしよう|Let's go to the cafe.",
        "カフェにしましょう|Let's go to the cafe.",
        "去咖啡馆吧。|Let's go to the cafe.",
        "카페에 가요.|Let's go to the cafe.",
    ),
}
