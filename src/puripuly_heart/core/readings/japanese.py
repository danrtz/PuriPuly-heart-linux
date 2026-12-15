from __future__ import annotations

import re
from collections.abc import Iterator

from .compact import choose as compact_reading
from .context import corrections
from .neural import disambiguate
from .resolution import HAN

_DIGITS = "一二三四五六七八九"
_ONES = ("", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう")
_DAYS = "ついたち ふつか みっか よっか いつか むいか なのか ようか ここのか とおか".split()
_NUMBER = re.compile(
    r"(?<![〇零一二三四五六七八九十百千万億兆\d])([一二三四五六七八九十]{1,3}|[0-9０-９]{1,2})(週間|時間|分間|日間|[月日時分人本匹歳回階個冊杯])"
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
    if unit == "日間" and 1 <= n <= 31:
        day = _counter(n, "日", False) or "いちにち"
        return day + "かん"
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
    if unit in {"歳", "冊", "回", "階", "個"}:
        if last in (0, 1, 8) or (last == 6 and unit in {"回", "階", "個"}):
            number = number[:-1] + "っ"
        suffix = {
            "歳": "さい",
            "冊": "さつ",
            "回": "かい",
            "階": "がい" if last == 3 else "かい",
            "個": "こ",
        }
        return number + suffix[unit]
    if unit in {"本", "匹", "分", "分間", "杯"}:
        contracted = last in (0, 1, 6, 8)
        if contracted:
            number = number[:-1] + "っ"
        if unit in {"分", "分間"}:
            return (
                number
                + ("ぷん" if contracted or last in (3, 4) else "ふん")
                + ("かん" if unit == "分間" else "")
            )
        endings = {
            "本": ("ほん", "ぼん", "ぽん"),
            "匹": ("ひき", "びき", "ぴき"),
            "杯": ("はい", "ばい", "ぱい"),
        }[unit]
        return number + endings[2 if contracted else 1 if last == 3 else 0]
    return None


_COMPOUNDS = {
    "会社": (
        "がいしゃ",
        frozenset(
            "株式 有限 合同 合資 合名 保険 旅行 運送 航空 関連 子 親 不動産 派遣 管理 証券 鉄道 電力 製薬 制作 建設 販売 広告 翻訳 紹介 通販 運行 バス 印刷 動産 提携 放送 通信 製造 施工 運営 開発 運輸 物流 ゲーム 清掃 製作".split()
        ),
    ),
    "日": (
        "び",
        frozenset(
            "誕生 記念 営業 定休 発売 開催 更新 公開 休業 締切 給料 開始 終了 予定 発表 出発 到着 指定 休館 受診 挙式 排卵 生理 満了 登録 休刊 来館 休診 試験 授業 配信 放送 発行 休校 入学 卒業 支払 購入 契約 受取 受付".split()
        ),
    ),
    "所": ("じょ", {"研究", "相談", "保健", "裁判", "停留"}),
    "風呂": ("ぶろ", {"露天", "水", "朝", "家族", "岩", "女", "男"}),
    "通り": (
        "どおり",
        frozenset(
            "予定 計画 予想 普段 希望 期待 言葉 注文 指示 約束 イメージ 公約 通常 平常 時間 ふだん 狙い".split()
        ),
    ),
    "作り": (
        "づくり",
        frozenset(
            "友達 仲間 思い出 料理 野菜 家 街 組織 店舗 雰囲気 作品 ゲーム チーム キャラ アバター お菓子 菓子 パン 物 もの 環境 健康 体".split()
        ),
    ),
    "人": (
        "じん",
        frozenset(
            "社会 芸能 有名 一般 国際 古代 地球 欧米 関西 香港 ユダヤ ポーランド ポルトガル 文化 宇宙 未来 現代 ロシア イタリア フィリピン アラブ スペイン メキシコ ブラジル インドネシア ベトナム タイ オランダ".split()
        ),
    ),
    "中": ("じゅう", {"世界", "日本", "国", "町", "街", "体", "家", "一年", "今日", "明日"}),
    "係": (
        "がかり",
        frozenset("受付 案内 管理 担当 会計 出納 福祉 保護 企画 予約 整理 道路 連絡 広報".split()),
    ),
    "菓子": ("がし", {"和", "洋", "駄", "生", "焼き", "干", "水", "茶", "綿", "砂糖"}),
    "布団": ("ぶとん", {"羽毛", "敷き", "掛け", "座", "毛", "肌"}),
    "袋": ("ぶくろ", {"紙", "ゴミ", "ごみ", "レジ", "ビニール", "手", "福", "買い物"}),
    "本": ("ぼん", {"単行", "文庫"}),
    "時計": ("どけい", {"腕", "置き", "掛け", "目覚まし", "砂", "懐中"}),
}


_FAMILY = {
    "母": "かあ",
    "父": "とう",
    "兄": "にい",
    "姉": "ねえ",
    "祖父": "じい",
    "祖母": "ばあ",
    "叔父": "おじ",
    "伯父": "おじ",
    "叔母": "おば",
    "伯母": "おば",
}
_WEEKDAY = dict(zip("月火水木金土日", "げつ か すい もく きん ど にち".split(), strict=True))
_PERSON = re.compile(
    r"(?:(?:会員|学生|受験生|初心者|参加者|利用者|初めて|希望|検討中|在住|出身|対象|登録済み|"
    r"未登録|参加|会社員|外国人|日本人|読者|ファン|経験者|未経験|同伴者|たくさん|多く|歳|"
    r"はじめて|未成年|在学中|在勤|在籍|お年寄り|お子様連れ|以上|以下|以外|まだ|苦手|ネイティブ|お(?:持ち|住ま?い|探し|考え|困り|越し|好み|勤め|悩み|求め|使い|申込み)|"
    r"ご(?:覧|存じ|存知|利用|希望|参加|検討中|来場|予約|登録|入会|購入|興味))の|"
    r"好きな|苦手な|得意な|必要な|興味がある|お持ちでない|お持ちで無い|お越しになった|"
    r"されている|している|くださる|おられる|いらっしゃる|された|いただいた|くださった|経験がない|お好きな|さまざまな|様々な)$"
)
_PERSON_AFTER = re.compile(
    r"を募集|募集中|は(?:ぜひ|是非|お気軽|ご相談)|の(?:ご参加|ご応募|応募)|限定|大歓迎|"
    r"が(?:多く|いらっしゃ|おられ)|も多数|でも安心|に(?:限り|お勧め|おすすめ|オススメ)"
)
_COMPARISON = re.compile(
    r"が(?:いい|良|よい|早|速|安|高|大き|小さ|強|弱|好き|楽|便利|簡単|まし|マシ|得|上手|安全|面白|正しい|近い|遠い|適切|優れ)"
)
_DURATION = re.compile(
    r"中|あたり|当たり|ごと|につき|平均|目|だけ|かけ|券|過ご|に?[一二三四五六七八九十何０-９0-9]+(?:回|本|時間|分|枚|杯)"
)
_WEEK_RANGE = re.compile(
    r"(?<![〇零一二三四五六七八九十百千万億兆\d])[月火水木金土日][〜～][月火水木金土日]"
)


def _contextual(text: str, start: int, base: str, reading: str, previous: str) -> str:
    end = start + len(base)
    if base in _FAMILY and text.startswith(("さん", "ちゃん", "さま", "様"), end):
        kin = _FAMILY[base]
        return kin.removeprefix("お") if previous == "お" else kin
    if base == "家" and previous == "お" and not text.startswith(("騒動", "芸", "柄"), end):
        return "うち"
    if base == "御" and text.startswith("社", end):
        return "おん"
    if base == "明後日":
        return "あさって"
    if (
        base == "方"
        and reading == "ほう"
        and (_PERSON.search(text, max(0, start - 12), start) or _PERSON_AFTER.match(text, end))
        and not _COMPARISON.match(text, end)
    ):
        return "かた"
    if base in _WEEKDAY:
        if (
            (
                start
                and end < len(text)
                and (text[start - 1], text[end]) in {("（", "）"), ("(", ")"), ("【", "】")}
            )
            or _WEEK_RANGE.match(text, start)
            or (start >= 2 and _WEEK_RANGE.fullmatch(text, start - 2, end))
        ):
            return _WEEKDAY[base]
    if (
        base == "中"
        and previous == "年"
        and re.search(
            r"(?<![一二三四五六七八九十百千万〇０-９0-9])[一１1]年$",
            text[max(0, start - 3) : start],
        )
    ):
        return "じゅう"
    if base == "年中" and previous in {"１", "1", "一"}:
        return "ねんじゅう"
    if base == "御" and text.startswith("礼", end):
        return "お"
    if base == "施工":
        return "せこう"
    if base == "他" and (
        end == len(text) or text.startswith(("、", "に", "は", "も", "を", "と", "。"), end)
    ):
        return "ほか"
    if base == "言う" and reading == "ゆう":
        return "いう"
    if base == "御礼":
        return "おれい"
    if (
        base == "行っ"
        and reading == "いっ"
        and (
            (
                previous not in {"へ", "に", "まで", "も"}
                and text.startswith(("ております", "ており、", "ておりまし", "ておりません"), end)
            )
            or re.search(
                r"(?:活動|募集|販売|調査|手術|サービス|診察|訓練|制作|相談|診療|工事|検査|研究|作業|イベント|授業|修理|発表|供養|配信)[をもは]$",
                text[max(0, start - 6) : start],
            )
        )
    ):
        return "おこなっ"
    compound = _COMPOUNDS.get(base)
    if compound and previous in compound[1]:
        return compound[0]
    if base == "日" and previous.endswith("曜"):
        return "び"
    if base == "私" and reading == "わたくし":
        if text.startswith(("生活", "有地", "物化", "企業"), end):
            return "し"
        if end == len(text) or not HAN.match(text, end) or text.startswith(("達", "自身"), end):
            return "わたし"
    if (
        base == "日本"
        and (previous not in {"全", "東", "西", "新"} or text.startswith(("語", "人"), end))
        and (
            end == len(text)
            or text[end] in "にでのはもへをがと、。？！"
            or text.startswith("から", end)
            or (
                HAN.match(text, end)
                and not text.startswith(
                    (
                        "一",
                        "代表",
                        "銀行",
                        "放送",
                        "郵便",
                        "武道館",
                        "生命",
                        "株式会社",
                        "電信電話",
                    ),
                    end,
                )
            )
        )
    ):
        return "にほん"
    if (
        base == "何"
        and not text.startswith(("か月", "か所", "か国", "か条", "しろ"), end)
        and text.startswith(("を", "も", "が", "し", "か", "に", "より"), end)
    ):
        return "なに"
    if base == "人気" and text.startswith(
        ("のない道", "のない場所", "のない夜道", "のない路地", "のない公園", "のない通り"), end
    ):
        return "ひとけ"
    if base == "空" and text.startswith(
        ("の箱", "の瓶", "の部屋", "の袋", "の容器", "のボトル", "のグラス", "の缶"), end
    ):
        return "から"
    if base == "箱" and (
        previous in {"この", "その", "あの", "どの"}
        or (previous == "の" and text.endswith("空の", 0, start))
    ):
        return "はこ"
    if base == "開く" and (
        text.endswith(("ドアが", "扉が", "店が", "窓が"), 0, start)
        or (start == 0 and text.startswith("まで待", end))
    ):
        return "あく"
    if (
        base.startswith("入")
        and reading.startswith("はい")
        and previous == "に"
        and text.endswith("気に", 0, start)
        and not text.endswith(("空気に", "電気に", "病気に"), 0, start)
    ):
        return reading[1:]
    return reading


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
            if unit == "日" and n == 1 and reading is None and _DURATION.match(text, m.end()):
                reading = "いちにち"
            if reading:
                numbers[m.start()] = (m[0], reading)
    end = 0
    previous = previous_reading = ""
    resolved = []
    eligible = set()
    for start, base, reading in tokens:
        if start < end:
            continue
        if base == "一昨" and text.startswith("日", start + 2) and start + 3 in boundaries:
            base, reading = "一昨日", "おととい"
        elif start in numbers and not (
            (base == "十分" and reading == "じゅうぶん")
            or (base == "五月" and reading == "さつき")
            or text.startswith(("さん", "様", "君", "氏"), start + len(numbers[start][0]))
        ):
            base, reading = numbers[start]
        elif base == "人" and start == end and previous in _COUNTRIES:
            reading = "じん"
        elif (
            base == "中"
            and start == end
            and previous in {"一日", "1日", "１日"}
            and previous_reading == "いちにち"
        ):
            reading = "じゅう"
        else:
            before = previous if start == end else ""
            contextual = _contextual(text, start, base, reading, before)
            if before and reading and contextual == reading:
                contextual = corrections("ja").get(f"{before}|{base}|{reading}", reading)
            if contextual == reading and reading:
                contextual = compact_reading(text, start, base, reading)
            if contextual == reading and reading:
                eligible.add(len(resolved))
            reading = contextual
        resolved.append((start, base, reading))
        end = start + len(base)
        previous, previous_reading = base, reading
    predictions = disambiguate(resolved, eligible)
    for i, (start, base, reading) in enumerate(resolved):
        yield start, base, predictions.get(i, reading)
