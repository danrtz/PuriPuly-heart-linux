from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from .annotation import ReadingAnnotation, ReadingScheme, ReadingSpan, grapheme_ends, valid_reading
from .context import corrections, polyphone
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
    "陽隊雙離難電靜領頭頻題風體麼黃點龍"
    "喪麗僕價傭側僂興馮衝涼創剎剝勁匱佔壓廁廈葉嚇嗎吶唄嗆啞嘩喲嘮"
    "囉餵噴囪夾寧盡屬豈嶄廡彈強惡掃掄搶擔擰撾挾擋掙摻擱摟攢斂鬥暈"
    "術桿槓櫃檔檻橫轂湯沒漚瀧淺漿濟湧渦漲漸漊瘧監矯禪稱籠纖紇約紀"
    "結絡綽繃綜綴緝縕縫繆繒罷翹脈腳臘薺蕩蒔蝦螞論識語謎謚謾譙賁賈"
    "賺蹌軋軻軸載轍適採釘釕鈀鑽鈿鐺銑鋌銚鋪鋦鋸鎬鏑鐔悶閬闍閼闕陸"
    "隱雋靚頁頃頡頦飲餾饢馱騎鮮鳥鵠齦"
    "淨雜儘絲類驗蓮靈眾闆馳產劇獨聞滾顏層趕嚐歷餅曬髒捨獲貓藥藝輔標狀濕緒張係經螢詞談雖婦環隨媽爺歡嬰遲剛願嚴謹輩瀏覽",
    "来个们备传亿儿别划动区参问单国团执报场奋学实写将专对导师"
    "带帮几厂广后从爱庆应戏择据数时暂书会东业乐样机岁气准满为"
    "热现画当发确礼种节红给统绿网线练总继续习圣声听脸与华万盖"
    "处号里里制见视亲觉观订讯训试话该认诞说调请谢读变让赞买资"
    "卖车软轻转这连周进游运过达远选还边医银录钱错键长门开间关"
    "阳队双离难电静领头频题风体么黄点龙"
    "丧丽仆价佣侧偻兴冯冲凉创刹剥劲匮占压厕厦叶吓吗呐呗呛哑哗哟唠"
    "啰喂喷囱夹宁尽属岂崭庑弹强恶扫抡抢担拧挝挟挡挣掺搁搂攒敛斗晕"
    "术杆杠柜档槛横毂汤没沤泷浅浆济涌涡涨渐溇疟监矫禅称笼纤纥约纪"
    "结络绰绷综缀缉缊缝缪缯罢翘脉脚腊荠荡莳虾蚂论识语谜谥谩谯贲贾"
    "赚跄轧轲轴载辙适采钉钌钯钻钿铛铣铤铫铺锔锯镐镝镡闷阆阇阏阙陆"
    "隐隽靓页顷颉颏饮馏馕驮骑鲜鸟鹄龈"
    "净杂尽丝类验莲灵众板驰产剧独闻滚颜层赶尝历饼晒脏舍获猫药艺辅标状湿绪张系经荧词谈虽妇环随妈爷欢婴迟刚愿严谨辈浏览",
)


_ADVERBS = frozenset(
    "慢慢 轻轻 认真 高兴 开心 悄悄 不断 偷偷 小心 不停 静静 突然 仔细 悄然 悄声 深深 愉快 默默 温柔 紧紧 兴奋 大声 安静 迅速 幸福 热情 直接 "
    "耐心 清楚 努力 轻松 准确 不住 快乐 冷静 用力 细心 小声 高声 缓缓 生气 疑惑 意外 温和 惊讶 热烈 积极 自然 专心 辛苦 拼命 顺手 坚决 快速 难过 清晰 自由 灵活 猛烈 "
    "勇敢 随意 持续 轻易 无奈 反复 飞快 顺利 成功 狠狠 亲切 渐渐".split()
)


_NEUTRAL_ENDINGS = frozenset(
    "朋友 先生 关系 消息 休息 利息 衣服 舒服 认识 丈夫 老婆 葫芦 葡萄 泥鳅 笑话 伙计 价钱 馒头 疙瘩 耳朵 姑娘 事情 眼睛 "
    "聪明 明白 麻烦 师傅 客气 脾气 力气 喉咙 眉毛 嘴巴 鼻子 脑袋 孩子 儿子 日子 椅子 房子 桌子 "
    "样子 意思 名字 头发 帽子 鞋子 袜子 裤子 杯子 盒子 筷子 觉得 记得 省得 舍得 使得 懂得 "
    "漂亮 暖和 凉快 便宜 热闹 清楚 石头 舌头 木头 里头 外头 胳膊 怎么 什么".split()
)
_UNMARKED = str.maketrans("āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ", "aaaaeeeeiiiioooouuuuüüüü")
_THIRD = re.compile("[ǎěǐǒǔǚ]")
_RISING = str.maketrans("ǎěǐǒǔǚ", "áéíóúǘ")
_NUMBER_WORDS = "一二三四五六七八九十百千万亿两几"


def _third_tones(text: str, syllables: list[str]) -> None:
    i = 0
    while i < len(text):
        start = i
        while i < len(text) and _THIRD.search(syllables[i]) and HAN.fullmatch(text[i]):
            i += 1
        if i - start == 2:
            syllables[start] = syllables[start].translate(_RISING)
        elif i - start > 2:
            from pypinyin.constants import PHRASES_DICT

            for j in range(i - 2, start - 1, -1):
                if (i - j) % 2 == 0 or text[j : j + 2] in PHRASES_DICT:
                    syllables[j] = syllables[j].translate(_RISING)
        i += 1


def _context_tone(text: str, i: int, reading: str) -> str:
    char = text[i]
    if len(text) == 1:
        return reading
    before = text[i - 1] if i else ""
    after = text[i + 1 : i + 2]
    pair = before + char
    if char == "子" and before and before in "男女孔太":
        return "zǐ"
    if (pair == "先生" and after in {"产", "活", "成", "效", "存", "病", "长"}) or (
        pair == "头发" and after in {"展", "言", "出", "票", "布", "挥", "现", "送", "生"}
    ):
        return reading
    if pair in _NEUTRAL_ENDINGS or (
        before == char
        and char in "爸妈哥姐妹弟奶爷爹婆公叔伯太姑婶舅娃宝看想说听试等问走玩聊谈坐找尝摸读写学"
    ):
        return reading.translate(_UNMARKED)
    if pair == "东西" and not text.startswith(
        ("东西方", "东西南北", "东西部", "东西向", "东西两", "东西走向"), i - 1
    ):
        return "xi"
    if (
        char == "个"
        and before
        and before in "这哪那是有来做吃买给几两半"
        and not text.startswith(("个人主义", "个人信息", "个性", "个体", "个别"), i)
    ):
        return "ge"
    if (
        char in "哦喽"
        and before
        and HAN.fullmatch(before)
        and (not after or not HAN.fullmatch(after))
    ):
        return "o" if char == "哦" else "lou"
    if char == "为" and after and after in "了何啥什":
        return reading
    if char == "为" and (
        (before and before in "认成作称以视变列沦改定名分转化即誉评最图均皆设选较尤约颇极")
        or (after and after in "主首例准由期止数限宜零")
        or text.endswith(
            (
                "以下",
                "总计",
                "总额",
                "价格",
                "原因",
                "结果",
                "时间",
                "数量",
                "数字",
                "比例",
                "总数",
                "所谓",
            ),
            0,
            i,
        )
    ):
        return "wéi"
    if (
        char == "只"
        and before
        and before in _NUMBER_WORDS
        and after not in {"有", "是", "要", "想", "能", "好", "会"}
    ):
        return "zhī"
    if char == "片" and before and before in _NUMBER_WORDS:
        return "piàn"
    if (
        char == "着"
        and before
        and before in "听等笑说走吃站跟坐拿带穿唱放玩抱拉盯忙"
        and after not in {"火", "急", "凉", "陆", "手", "迷"}
    ):
        return "zhe"
    if char == "倒" and before and before in "摔绊晕推跌醉撞踢打压扑砍击":
        return "dǎo"
    if (
        char == "来"
        and i >= 2
        and before in "出回下上过进起"
        and text[i - 2] in "拿走取看说想跑带站飞找听跳搬拉爬坐起叫传救扔买送赶退伸逃转打"
    ):
        return "lai"
    if char in "得了地":
        return _particle_tone(text, i, before, after, reading)
    return reading


def _particle_tone(text: str, i: int, before: str, after: str, reading: str) -> str:
    char = text[i]
    if char in "得了":
        pos = i - 1 if char == "了" else i
        if (
            pos > 0
            and text.startswith("得了", pos)
            and text[pos - 1] in "来去吃喝看坐走动说做开受买付等飞听住用"
        ):
            return "de" if char == "得" else "liǎo"
    if char == "了" or not after or not HAN.fullmatch(after):
        return reading
    if char == "得" and (
        after in "失意知益分奖票罪胜势"
        or (after == "到" and (not before or before not in "看听找见收拿摸想买"))
    ):
        return "dé"
    if (
        char == "得"
        and (not before or not HAN.fullmatch(before))
        and after in "去来走做等看先让把赶带接加找靠注"
    ):
        return "děi"
    if char == "得" and before:
        if before in "获取所赢博心" or (before == "不" and after == "不"):
            return reading
        if (
            before in "觉懂记显变累吓气急笑忙哭疼弄饿热冷害逼使闹惹羞藏跑唱砸乐踢写晒馋喘瘦胖装听"
            and after not in "主力体"
        ):
            return "de"
        if (
            before in "我你他她咱们还就都也总又非可那这先"
            and after
            in "去来走回做等看买说问上先学把用找换带给赶再多加请让靠有跟从往注花吃下好要准接交帮照借开留陪"
        ):
            return "děi"
        if (
            before in "说讲做玩写跳学扫看长吃睡过打走读开想叫住飞穿聊买卖坐抓洗摔碰"
            and after in "好对快慢清高很真太不多少开怎见懂像非常特别上下起出到过了远合住动有难够"
        ):
            return "de"
    if char == "地" and after in "点图区方位铁理址板球带震名形貌产面道质狱标块":
        return reading
    if (
        char == "地"
        and i >= 2
        and (
            text[i - 2 : i] in _ADVERBS
            or (text[i - 2] == before and before in "快慢悄偷轻好高紧愣渐暗狠淡静深")
            or text.endswith(
                ("不禁", "不由自主", "悄无声息", "不约而同", "不知不觉", "兴致勃勃"), 0, i
            )
        )
    ):
        return "de"
    return reading


def _sandhi(text: str, syllables: list[str], i: int) -> str:
    reading = syllables[i]
    char = text[i]
    if i + 1 == len(text) or not HAN.fullmatch(text[i + 1]):
        return reading
    before = text[i - 1] if i else ""
    after = text[i + 1]
    if before == after and before in "看想听试说问走等学找做读玩会能去来要好行对":
        return "yi" if char == "一" else "bu"
    if char == "一" and (
        (before and before in "第初唯统周之二三四五六七八九十百千万零〇一")
        or text.endswith("星期", 0, i)
        or after in "零〇一二三四五六七八九"
        or (after == "点" and i + 2 < len(text) and text[i + 2] in "零一二三四五六七八九")
        or text.startswith(("一月", "一日", "一号"), i)
    ):
        return "yī"
    if char == "一" and after == "个":
        return "yí"
    if char == "不" and after == "一":
        return "bù"
    following = syllables[i + 1]
    if any(mark in following for mark in "àèìòùǜ"):
        return "yí" if char == "一" else "bú"
    if char == "一" and any(mark in following for mark in "āēīōūǖáéíóúǘǎěǐǒǔǚ"):
        return "yì"
    return reading


def _mandarin(text: str) -> Iterator[tuple[int, int, str]]:
    from pypinyin import Style, lazy_pinyin

    lookup = text.translate(_TRADITIONAL)
    lookup = re.sub("乾(?=杯|燥|净|淨|脆|涉|粮|嘛|冰|洗|活)|(?<=[晒风饼擦])乾", "干", lookup)
    lookup = re.sub("沈(?=重|默|思|睡|迷|浸|没|淀|稳|闷|静|着)|(?<=[消深低下])沈", "沉", lookup)
    lookup = re.sub(
        "(?<=[看听想等笑说走吃站跟坐拿带穿唱放玩抱拉盯接忙])著(?!作|名|书|称)", "着", lookup
    )
    syllables = lazy_pinyin(lookup, style=Style.TONE, errors=list, v_to_u=True)
    if len(syllables) != len(text):
        return
    syllables = [_context_tone(lookup, i, polyphone(lookup, i, s)) for i, s in enumerate(syllables)]
    for match in re.finditer("[一不]", lookup):
        i = match.start()
        syllables[i] = _sandhi(lookup, syllables, i)
    _third_tones(lookup, syllables)
    for match in HAN.finditer(text):
        index = match.start()
        yield index, index + 1, syllables[index]


_INSERT_N = re.compile(
    r"^(?:(?P<tail_boundary>지하철역|나뭇잎|서울역|집안일)|알약|물약|담요(?!양)|색연필|꽃잎|깻잎|한여름|학여울|막일|솜이불|맨입|한입|눈요기|늦여름|밭일|뒷일|옛이야기|뒷이야기|볼일|검열)"
)
_ASPIRATED = re.compile("[닫굳묻갇받걷굽잡입접좁넓높막먹익식찍밝][히혀혔힐힌힘힙]")
_STEMS = str.maketrans(
    "닫굳묻갇받걷굽잡입접좁넓높막먹익식찍밝", "다구무가바거구자이저조널노마머이시찌발"
)


def _aspirate(match: re.Match[str]) -> str:
    stem, ending = match.group()
    initial = "ᄎ" if stem in "닫굳묻갇받걷" else "ᄑ" if stem in "굽잡입접좁넓높" else "ᄏ"
    ending = unicodedata.normalize("NFD", ending)
    return stem.translate(_STEMS) + unicodedata.normalize("NFC", initial + ending[1:])


_NASAL_L = re.compile(
    r"(?:생산[량력]|의견란|공권력|동원령|흡인력|향신료|상견례|등산로|신문로|결단력|판단력|표현력|추진력|"
    r"[무유이일다범]신론|음운론|이원론|그린란(?=드)|온라(?=인)|다운로(?=드)|원룸)"
)
_PARTICLES = re.compile(
    r"(?:으로부터|에서부터|에게서|한테서|으로|에서|에게|한테|부터|까지|처럼|보다|마저|조차|마다|랑|이랑|의|에|로|과|와|을|를|이|가)(?:도|는|은|만)?$|[도는은만]$"
)
_DISTRICTS = re.compile(
    r"^(?:(?:삼죽|대덕|청운|내촌|서종|옥천|강하|양서|개군|지평|양동|단월|용문)면|(?:인왕|대성|금성|죽산|성산|광덕|동산|중앙|용산|사창|성내|신흥|남산)리)(?=$|에서|까지|부터|로|에|의|은|는|도|만)"
)
_COMPOUND_CODA = re.compile(
    r"[맛멋뜻끝것릇닷낮](?=없)|뜻(?=있)|[웃윗겉](?=옷)|웃(?=어른)|값(?=어치)"
)
_PALATAL = re.compile(r"붙([임여였일인입])")
_PALATAL_ENDING = str.maketrans("임여였일인입", "침처쳤칠친칩")


def _insertion(word: str) -> list[int]:
    compound = _INSERT_N.match(word)
    if compound:
        return [compound.end() - 1 if compound["tail_boundary"] else 1]
    table = corrections("ko")
    if word in table:
        return table[word]
    particle = _PARTICLES.search(word)
    return table.get(word[: particle.start()], []) if particle and particle.start() >= 2 else []


def _simple_coda(match: re.Match[str]) -> str:
    ch = match.group()
    if ch == "값":
        return "갑"
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", ch)[:2] + "ᆮ")


def _romanize(word: str) -> str:
    from ko_pron import romanise

    district = _DISTRICTS.match(word)
    if district:
        split = district.end() - 1
        return romanise(word[:split], "rr") + "-" + romanise(word[split:], "rr")
    insertion = _insertion(word)
    nasal = [m.end() - 1 for m in _NASAL_L.finditer(word)]
    word = _ASPIRATED.sub(_aspirate, word)
    word = _PALATAL.sub(lambda m: "부" + m[1].translate(_PALATAL_ENDING), word)
    word = _COMPOUND_CODA.sub(_simple_coda, word)
    word = re.sub("닭(?=[가-깋])", "닥", word).replace("넓적", "넙적").replace("곧이어", "고디어")
    if word.endswith("히읗"):
        word = word[:-1] + "히읃"
    reading = romanise(word, "rr", ni=insertion, nn=nasal)
    return re.sub(r"(j|ch)yeo", r"\1eo", reading)


def _korean(text: str) -> Iterator[tuple[int, int, str]]:
    for match in HANGUL.finditer(text):
        yield *match.span(), _romanize(unicodedata.normalize("NFC", match.group()))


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
        surname_ends = set()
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
                if fields[2:4] == ["人名", "姓"]:
                    surname_ends.add(offset)
                if len(fields) > 17:
                    reading = fields[17].translate(_KANA_TO_HIRAGANA)
            tokens.append((start, base, reading))
        for start, base, reading in adjusted_tokens(text, tokens, surname_ends):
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
