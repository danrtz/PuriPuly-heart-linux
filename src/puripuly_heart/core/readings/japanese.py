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
    r"(?<!\d[.,，．])(?<![〇零一二三四五六七八九十百千万億兆\d])([一二三四五六七八九十]{1,3}|[0-9０-９]{1,2})(週間|時間|分間|日間|周年|店舗|種類|か月|ヶ月|カ月|[月日時分人本匹歳回階個冊杯泊色点周票軒機曲発社戦歩通件着])"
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


_CONTRACTED = dict(
    zip(
        "点 周 周年 軒 機 曲 社 戦 件 着 通 店舗 種類 か月 ヶ月 カ月".split(),
        "てん しゅう しゅうねん けん き きょく しゃ せん けん ちゃく つう てんぽ しゅるい かげつ かげつ かげつ".split(),
        strict=True,
    )
)
_H_COUNTERS = {
    "泊": ("はく", "ぱく"),
    "票": ("ひょう", "ぴょう"),
    "発": ("はつ", "ぱつ"),
    "歩": ("ほ", "ぽ"),
}


_LARGE = re.compile(
    r"(?<!\d[.,，．])(?<![0-9０-９〇一二三四五六七八九十百千万億兆])([1-9１-９][0-9０-９]{0,3})(万|億)"
)


def _large(n: int, unit: str) -> str:
    thousands, rem = divmod(n, 1000)
    hundreds, rem = divmod(rem, 100)
    tens, ones = divmod(rem, 10)
    thousands_reading = {0: "", 1: "いっせん", 3: "さんぜん", 8: "はっせん"}.get(
        thousands, _ONES[thousands] + "せん"
    )
    hundreds_reading = {0: "", 1: "ひゃく", 3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}.get(
        hundreds, _ONES[hundreds] + "ひゃく"
    )
    remainder = (_ONES[tens] if tens > 1 else "") + ("じゅう" if tens else "") + _ONES[ones]
    number = thousands_reading + hundreds_reading + remainder
    return number + {"万": "まん", "億": "おく"}[unit]


def _counter(n: int, unit: str, after_month: bool) -> str | None:
    if n == 0:
        return {"時": "れいじ", "分": "れいふん", "人": "ぜろにん"}.get(unit)
    tens, last = divmod(n, 10)
    prefix = (_ONES[tens] if tens > 1 else "") + ("じゅう" if tens else "")
    number = prefix + _ONES[last]
    if unit == "色":
        return (number[:-1] + "っ" if last in (0, 1, 8) else number) + "しょく"
    if unit in _CONTRACTED:
        if last in (0, 1, 8) or (last == 6 and _CONTRACTED[unit].startswith(("け", "き", "か"))):
            number = number[:-1] + "っ"
        return number + _CONTRACTED[unit]
    if unit in _H_COUNTERS:
        if last in (0, 1, 6, 8):
            return number[:-1] + "っ" + _H_COUNTERS[unit][1]
        plain, voiced = _H_COUNTERS[unit]
        return number + (voiced if last == 3 or (unit == "歩" and last == 4) else plain)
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
    if unit in {"日", "日間"} and n > 31:
        return number + "にち" + ("かん" if unit == "日間" else "")
    if unit == "人":
        if n in (1, 2):
            return "ひとり" if n == 1 else "ふたり"
        return (prefix + "よ" if last == 4 else number) + "にん"
    if unit == "歳" and n == 20:
        return "はたち"
    if unit == "週間":
        return (number[:-1] + "っ" if last in (0, 1, 8) else number) + "しゅうかん"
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
            "株式 有限 合同 合資 合名 保険 旅行 運送 航空 関連 子 親 不動産 派遣 管理 証券 鉄道 電力 製薬 制作 建設 販売 広告 翻訳 紹介 通販 運行 バス 印刷 動産 提携 放送 通信 製造 施工 運営 開発 運輸 物流 ゲーム 清掃 製作 大 対象 調剤 合弁 出資 事業 協力 銀行 運用 マネジメント コンサルティング カード 代行 支援 調査 運航 レンタル 携帯 電話 建築 企画 外資 人材 採用 経営 配送 仲介 保証 合併 譲受 譲渡".split()
        ),
    ),
    "日": (
        "び",
        frozenset(
            "誕生 記念 営業 定休 発売 開催 更新 公開 休業 締切 給料 開始 終了 予定 発表 出発 到着 指定 休館 受診 挙式 排卵 生理 満了 登録 休刊 来館 休診 試験 授業 配信 放送 発行 休校 入学 卒業 支払 購入 契約 受取 受付 取得 相談 希望 活動 返却 巡回 開館 閉館 入籍 掲載 最終 出社 休院 設立 配達 入荷 発送 登校 退院 通院 受験 配送 出荷 利用 返済 決済 引渡".split()
        ),
    ),
    "所": (
        "じょ",
        frozenset(
            "研究 相談 保健 裁判 停留 投票 印刷 待合 登記 出張 連絡 教習 給水 喫煙 取引 避難 作業".split()
        ),
    ),
    "風呂": (
        "ぶろ",
        frozenset(
            "露天 水 朝 家族 岩 女 男 桧 檜 ひのき ヒノキ 千人 酵素 砂 貸切 薬 五右衛門 石 内 岩盤 洞窟 樽 泡 陶器 釜 野天 潮 貸し切り".split()
        ),
    ),
    "通り": (
        "どおり",
        frozenset(
            "予定 計画 予想 普段 希望 期待 言葉 注文 指示 約束 イメージ 公約 通常 平常 時間 ふだん 狙い 発表 願い 望み これまで いつも タイトル 名前 内容 筋 道理 定刻 理論 教科書 文字 駅前 商店街 表参道 立花 家具屋 指 竹下 目黒 小町 明治 平和 銀座 中央 公園 本町".split()
        ),
    ),
    "作り": (
        "づくり",
        frozenset(
            "友達 仲間 思い出 料理 野菜 家 街 組織 店舗 雰囲気 作品 ゲーム チーム キャラ アバター お菓子 菓子 パン 物 もの 環境 健康 体 住まい きっかけ 畑 米 バター チョコ ケーキ お酒 商品 関係 国 地域 庭 学校 町 人 紙 音 音楽 服 手 洋服 花壇 グッズ 友だち 思い出 身体 ルール まち 基盤 土台 場所 場".split()
        ),
    ),
    "人": (
        "じん",
        frozenset(
            "社会 芸能 有名 一般 国際 古代 地球 欧米 関西 香港 ユダヤ ポーランド ポルトガル 文化 宇宙 未来 現代 ロシア イタリア フィリピン アラブ スペイン メキシコ ブラジル インドネシア ベトナム タイ オランダ".split()
        ),
    ),
    "中": ("じゅう", {"世界", "日本", "国", "町", "街", "体", "家", "一年", "今日", "明日"}),
    "主": (
        "ぬし",
        frozenset("事業 雇い 依頼 注文 発注 買い 売り 持ち 飼い 施 貸し 借り 家 広告 経営".split()),
    ),
    "使い": ("づかい", frozenset("普段 ふだん 日常 心 気 言葉 小 自宅 人 金 色 筆 仮名".split())),
    "切り": (
        "ぎり",
        frozenset("みじん 千 輪 薄 厚 細 ぶつ いちょう 角 乱 斜め 小口 拍子木 ざく".split()),
    ),
    "深い": (
        "ぶかい",
        frozenset("味わい 含蓄 興味 感慨 意義 注意 用心 関心 愛情 印象 趣 奥 思い出".split()),
    ),
    "祭": ("さい", frozenset("文化 音楽 映画 学園 大学 体育 前夜 収穫 芸術 誕生 御柱".split())),
    "市場": ("いちば", frozenset("楽天 黒門 近江町 魚 青空 朝 公設".split())),
    "時": (
        "じ",
        frozenset(
            "申込 申し込み 支払い 注文 利用 購入 予約 受付 登録 入場 退場 使用 起動 終了 開始 開店 閉店 到着 出発 出勤 退勤 災害 緊急 発生 混雑 運転 撮影 表示 保存 入力 作成 ログイン 加入 解約 来店 入会 申請 提出 受取 届け".split()
        ),
    ),
    "付": (
        "つき",
        frozenset(
            "風呂 食 トイレ 条件 家具 保証 朝食 夕食 台座 手すり 紐 マニュアル 特典 駐車場 バス 露天風呂".split()
        ),
    ),
    "口": (
        "ぐち",
        frozenset(
            "キズ 傷 投入 差し込み 東 西 南 北 中央 非常 八重洲 改札 出入り 出入 乗車 窓".split()
        ),
    ),
    "組": (
        "ぐみ",
        frozenset("年長 年少 年中 赤 白 青 黄 桜 さくら つき ひよこ うさぎ 花 雪 星".split()),
    ),
    "係": (
        "がかり",
        frozenset(
            "受付 案内 管理 担当 会計 出納 福祉 保護 企画 予約 整理 道路 連絡 広報 振興 境界 占用 窓口 相談 税務 総務 調査 教育 保険 健康 事務 編集 記録 清掃 配布 誘導 営繕 指導 審査 世話 施設 保全 政策 公園 整備 建設 推進 業務 運営 開発 支援 文化 交流 促進".split()
        ),
    ),
    "菓子": (
        "がし",
        frozenset("和 洋 駄 生 焼き 干 水 茶 綿 砂糖 スナック 焼 豆 米 チョコレート".split()),
    ),
    "布団": ("ぶとん", {"羽毛", "敷き", "掛け", "座", "毛", "肌"}),
    "袋": (
        "ぶくろ",
        frozenset(
            "紙 ゴミ ごみ レジ ビニール 手 福 買い物 手提げ ポリ 指定 布 お楽しみ 巾着".split()
        ),
    ),
    "本": ("ぼん", frozenset("単行 文庫 新刊 初版 原作 サイン マニュアル 攻略 解説 同人".split())),
    "勝手": ("がって", {"使い"}),
    "狩り": (
        "がり",
        frozenset(
            "紅葉 いちご イチゴ 苺 果物 なし 梨 ぶどう 葡萄 りんご みかん さくらんぼ 桃 栗 きのこ".split()
        ),
    ),
    "買い": ("がい", frozenset("信用 指名 まとめ 大人 衝動 爆 先物 現物 ジャケ 青田 箱".split())),
    "好み": (
        "ごのみ",
        frozenset("私 自分 あなた アナタ 茶人 君 子供 若者 男性 女性 人 彼 彼女".split()),
    ),
    "醤油": ("じょうゆ", frozenset("わさび だし 薄口 濃口 生 刺身 たまり 酢 出汁 減塩".split())),
    "処": ("どころ", {"食事", "飲み", "休み", "見", "酒", "甘味", "そば", "お食事"}),
    "坂": ("ざか", {"神楽", "宮益", "乃木", "道玄", "赤", "桜"}),
    "好き": (
        "ずき",
        frozenset(
            "VR VRChat VRC ＶＲ FPS PC AI アバター 音楽 料理 ゲーム 読書 動物 猫 犬 旅行 旅 車 酒 お酒 甘い物 甘いもの 菓子 お菓子 花 自然 温泉 映画 漫画 アニメ 釣り 写真 スポーツ 野球 人間 世話 話 パン 本 コーヒー 辛いもの サッカー ダンス カラオケ 歌 ポケモン".split()
        ),
    ),
    "星": ("ぼし", {"一番", "いちばん", "流れ", "綺羅", "勝ち", "負け", "白", "黒"}),
    "止め": (
        "どめ",
        frozenset("日焼け 通行 痛み 滑り 咳 車 髪 色 血 雨 足 下痢 酔い".split()),
    ),
    "不足": (
        "ぶそく",
        frozenset(
            "水 食料 人 人手 睡眠 運動 栄養 経験 勉強 準備 練習 努力 予算 資金 資源 説明 時間 能力 人員 技術 確認 認識 電力 知識 愛情 注意 材料".split()
        ),
    ),
    "払い": (
        "ばらい",
        frozenset(
            "現金 カード 分割 前 後 月 年 日 一括 先 即 都度 給料 着 元 ツケ ボーナス リボ 厄".split()
        ),
    ),
    "試合": (
        "じあい",
        frozenset("国際 交流 練習 公式 親善 挑戦 決勝 名 初 好 大".split()),
    ),
    "畑": (
        "ばたけ",
        frozenset(
            "花 お花 野菜 ひまわり ヒマワリ ぶどう ブドウ 葡萄 茶 麦 小麦 芋 いも じゃがいも りんご みかん 大根 そば 蕎麦 菜の花 ラベンダー".split()
        ),
    ),
    "焼酎": ("じょうちゅう", {"麦", "芋", "いも", "黒糖", "米", "そば"}),
    "通い": ("がよい", {"病院", "学校", "塾", "ジム", "大学", "習い事", "毎日", "歯医者"}),
    "汁": (
        "じる",
        frozenset(
            "味噌 みそ 豚 とん 貝 魚 肉 草 雑煮 大根 潮 青 煮 絞り しぼり 吸い なめこ けんちん すまし".split()
        ),
    ),
    "粉": ("こ", frozenset("小麦 そば 蕎麦 片栗 きな パン 天ぷら 米 薄力 強力".split())),
    "音": (
        "おん",
        frozenset(
            "システム メール 通知 着信 操作 電子 効果 警告 アラーム 爆 発信 機械 雑 環境 心 生活 録".split()
        ),
    ),
    "付け": ("づけ", frozenset("義務 位置 意味 動機 理由 関連 格 名 裏".split())),
    "物": (
        "もの",
        frozenset(
            "洗濯 食べ 飲み 読み 書き 忘れ 買い 贈り 落とし 持ち 編み 探し 乗り 着る 宝 揚げ 借り 預かり".split()
        ),
    ),
    "時計": (
        "どけい",
        frozenset("腕 置き 掛け 目覚まし 砂 懐中 体内 置 ブランド 機械 鳩 電波 掛 高級".split()),
    ),
}


_FOLLOWING = {
    "御": (
        ("お", tuple("茶 菓子 風呂 酒 手洗 願い 知らせ 祝い 土産 礼".split())),
        ("おん", tuple("社 柱祭".split())),
    ),
    "今日": (("きょう", tuple("一日 中 も は の予定 から まで だった だけ こそ".split())),),
    "生": (
        (
            "なま",
            tuple(
                "配信 放送 中継 演奏 写真 動画 ビール 映像 音声 実況 出演 ライブ 豆 餃子 卵 野菜 魚 肉 チョコ クリーム ハム".split()
            ),
        ),
    ),
    "今": (
        ("いま", tuple("気になる 大人気 大注目 人気 話題 注目 流行 一番 最も すぐ 現在".split())),
        ("こん", tuple("シーズン シリーズ 大会 期 学期 年度 学年 世紀".split())),
    ),
    "前": (("ぜん", tuple("議長 会長 社長 首相 大統領 シーズン 年度 学期 政権".split())),),
    "同人": (
        ("どうじん", tuple("誌 イベント 活動 サークル 作品 ゲーム 作家 音楽 即売会".split())),
    ),
    "実": (
        ("じっ", tuple("体験 社会 店舗 生活 世界 際 戦 験 績 質 感 効 施".split())),
        ("み", tuple("が熟 がなっ がつく のつく に育 をつけ を結".split())),
    ),
    "白": (("はく", ("内障",)),),
    "何": (("なに", tuple("サイズ 色 味 何 ？ はなくとも".split())),),
    "四": (("よっ", ("つ",)),),
    "七": (("しち", tuple("福神 五三 転八倒".split())),),
    "一": (("いっ", tuple("戸建 回転 瞬 生懸命".split())),),
}
_PRECEDING = {
    "下": (
        (
            "した",
            tuple("木の 桜の 屋根の 机の ベッドの テーブルの 橋の 階段の 足の 画面の".split()),
        ),
    ),
    "縁": (
        (
            "ふち",
            tuple(
                "花弁の 葉の 眼鏡の 窓の コップの 皿の ウィンドウの 崖の テーブルの 帽子の".split()
            ),
        ),
    ),
    "表し": (("ひょうし", tuple("敬意を 謝意を 感謝を 哀悼の意を 祝意を 遺憾の意を".split())),),
    "通り": (("どおり", ("これまで",)),),
}
_WORDS = {
    "各校": "かっこう",
    "台北": "たいぺい",
    "近々": "ちかぢか",
    "帆船": "はんせん",
    "歯肉": "しにく",
    "施工": "せこう",
    "御礼": "おれい",
    "明後日": "あさって",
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
    r"はじめて|未満|大勢|沢山|全て|すべて|一部|年配|高齢|若年|世代|大人|女性|男性|異性|現職|家族連れ|初診|初参加|患者|海外|地元|地域|近隣|会場|外国|"
    r"始めて|新患|短期滞在|長期滞在|連泊|年次生|現役|お子様連れ|お子さん連れ|花粉症|熱中症|産後|お疲れ|同伴|妊娠中|お勤め|ご利用中|お店|スタッフ|プレイヤー|プレーヤー|ネイティブ|担当|係|役員|プロ|プロフェッショナル|関係者|新規|未成年|在学中|在勤|在籍|お年寄り|以上|以下|以外|まだ|苦手|お(?:持ち|住ま?い|探し|考え|困り|越し|好み|勤め|悩み|求め|使い|申込み)|"
    r"ご(?:覧|存じ|存知|利用|希望|参加|検討中|来場|予約|登録|入会|購入|興味))の|"
    r"好きな|苦手な|得意な|必要な|興味がある|お持ちでない|お持ちで無い|お越しになった|"
    r"(?:[一-龯]{1,8}者|[０-９0-9一二三四五六七八九十数]+(?:代|名|人))の|初めて来た|ご覧になった|若い|お疲れの|お困りの|慣れた|希望する|来られた|いただく|頂いた|"
    r"お越しの|ご参加の|お申し込みの|ご検討中の|申し込まれた|参加された|受験する|希望される|お探しの|経験のある|お持ちの|なさった|興味のある|くださった|されている|している|くださる|おられる|いらっしゃる|された|いただいた|招待した|お子さま連れの|参加した|利用した|登録した|思われた|開設した|招かれた|ご覧の|同じ境遇の|お住まいの|入会した|お申し込みになる|お考えの|されなかった|していない|されていない|いただける|できる|働く|お会いした|通勤する|通学する|お悩みの|勤めている|経験がない|お好きな|さまざまな|様々な)$"
)
_PERSON_AFTER = re.compile(
    r"が(?:働|参加|来場|集ま|登録|応募|利用)|へのご案内|のための|も(?:安心|ご安心|ご利用)|のみご利用|の皆様|にもおすすめ|に最適|には無料|専用|"
    r"を募集|募集中|は(?:ぜひ|是非|お気軽|ご相談)|の(?:ご参加|ご応募|応募)|限定|大歓迎|"
    r"が(?:多く|多い|いらっしゃ|おられ)|も多数|でも安心|に(?:限り|お勧め|おすすめ|オススメ)"
)
_COMPARISON = re.compile(
    r"が(?:ずっと|もっと|断然|少し)?(?:いい|良|よい|早|速|安|高|大き|小さ|強|弱|好き|楽|便利|簡単|まし|マシ|得|上手|安全|面白|正しい|近い|遠い|適切|優れ)"
)
_MINUTE_CONTEXT = tuple(
    "の動画 の曲 の休憩 の制限 の短い の時間 のスピーチ の番組 の遅れ の場所 の距離 のところ の所要 のとこ の道のり の授業".split()
)
_DURATION = re.compile(
    r"おき|も早|よろしく|何も|数分|で読|の約|に?[０-９0-9]+(?:万|件|時間)|でした|になり|になる|を過ご|を楽し|が終|が始|を満喫|の仕事|の雨量|の生活|の終わり|の始まり|の流れ|中|あたり|当たり|で上達|で上手|ででき|で完成|で終|で十分|ごと|につき|平均|目|だけ|かけ|券|過ご|に?[一二三四五六七八九十何０-９0-9]+(?:回|本|時間|分|枚|杯)"
)
_WEEK_RANGE = re.compile(
    r"(?<![〇零一二三四五六七八九十百千万億兆\d])[月火水木金土日][〜～][月火水木金土日]"
)


_FOOD = re.compile(
    r"スープ|カレー|ラーメン|キムチ|料理|唐辛子|調味料|香辛料|麻婆|ソース|わさび|担々麺|味付け|食べ|辛い(?:味|物|もの|のが苦手|の苦手)"
)


def spicy_context(text: str, start: int) -> bool:
    local = (
        re.split(r"[。！？!?\n]", text[:start])[-1][-14:]
        + re.split(r"[。！？!?\n]", text[start:])[0][:16]
    )
    return bool(
        _FOOD.search(local)
        and not re.search(
            r"辛い(?:話|時|経験|日|気持ち|仕事)|(?:作る|食べる|飲む|待つ|する)の(?:が|は)辛", local
        )
    )


def _contextual(text: str, start: int, base: str, reading: str, previous: str) -> str:
    end = start + len(base)
    if base == "何時ごろ" and not text.endswith("何", 0, start):
        return "なんじごろ"
    if base.startswith("辛") and reading.startswith("つら") and spicy_context(text, start):
        return "から" + reading[2:]
    for kana, contexts in _FOLLOWING.get(base, ()):
        if text.startswith(contexts, end):
            return kana
    for kana, contexts in _PRECEDING.get(base, ()):
        if text.endswith(contexts, 0, start):
            return kana
    if base in _WORDS:
        return _WORDS[base]
    if base in _FAMILY and text.startswith(("さん", "ちゃん", "さま", "様"), end):
        kin = _FAMILY[base]
        return kin.removeprefix("お") if previous == "お" else kin
    if base == "家" and previous == "お" and not text.startswith(("騒動", "芸", "柄"), end):
        return "うち"
    if base == "柱" and previous == "御" and text.startswith("祭", end):
        return "ばしら"
    if base == "祭" and text.endswith("御柱", 0, start):
        return "さい"
    if base == "何時頃" and text.startswith(("に集合", "に会", "がいい", "に着"), end):
        return "なんじごろ"
    if base == "何時" and (
        previous == "今"
        or text.startswith(
            (
                "何分",
                "半",
                "ですか",
                "に集合",
                "に会",
                "ぐらい",
                "がいい",
                "が良い",
                "頃",
                "ごろ",
                "から",
                "まで",
                "なら",
            ),
            end,
        )
    ):
        return "なんじ"
    if (
        base == "方"
        and text.endswith(
            (
                "日本の",
                "台湾の",
                "アメリカの",
                "中国の",
                "韓国の",
                "地元の",
                "海外の",
                "外国の",
                "どちらの",
            ),
            0,
            start,
        )
        and text.startswith(
            (
                "ですか",
                "でしょうか",
                "なんですか",
                "です。",
                "と話",
                "とお話",
                "に会",
                "がいらっしゃ",
            ),
            end,
        )
    ):
        return "かた"
    if (
        base == "頭"
        and text.startswith("文字", end)
        and not text.startswith(("文字D", "文字Ｄ"), end)
    ):
        return "かしら"

    if (
        base == "方"
        and reading == "ほう"
        and (_PERSON.search(text, max(0, start - 12), start) or _PERSON_AFTER.match(text, end))
        and not _COMPARISON.match(text, end)
    ):
        return "かた"
    if base == "方" and previous in {
        "先生",
        "先輩",
        "皆様",
        "皆さま",
        "様",
        "さま",
        "あなた",
        "貴方",
        "旦那",
    }:
        return "がた"
    if base == "沿い" and previous and (HAN.search(previous) or previous.endswith("どおり")):
        return "ぞい"
    if (
        base == "分"
        and previous.isdecimal()
        and 2 <= len(previous) <= 4
        and int(previous) > 60
        and not text.startswith("の", end)
    ):
        return "ぷん" if int(previous) % 10 in (0, 1, 3, 4, 6, 8) else "ふん"
    if base == "日" and previous.isdecimal() and len(previous) >= 3:
        return "にち"
    if base in {"箱", "鉢"} and (
        not previous
        or previous
        in {
            "の",
            "に",
            "は",
            "を",
            "が",
            "と",
            "な",
            "た",
            "る",
            "い",
            "も",
            "、",
            "。",
            "から",
            "で",
            "この",
            "その",
            "あの",
            "どの",
        }
    ):
        return "はこ" if base == "箱" else "はち"
    if base == "人" and previous.endswith(("万", "億")) and previous[0].isdecimal():
        return "にん"
    if base == "棟" and (
        previous.isdecimal()
        or previous in _VALUES
        or previous in {"号", "何", "全", "新", "別", "本", "病", "管理", "研究"}
    ):
        return "とう"
    if base == "後" and previous == "その" and not text.startswith(("で", "すぐ", "に続"), end):
        return "ご"
    if (
        base == "後"
        and (
            start == 0
            or previous == "、"
            or (previous in {"（", "("} and text.startswith("の", end))
        )
        and text.startswith(("に", "の時代", "の世", "の歴史"), end)
        and not text.startswith(("にし", "にする", "に回", "に続", "の方"), end)
    ):
        return "のち"
    if base == "月" and (previous == "ひと" or text.startswith(("会費", "単位"), end)):
        return "つき"
    if (
        base == "学"
        and text.startswith(("科", "校", "級", "期"), end)
        and not text.startswith(("科学", "校舎", "期間"), end)
    ):
        return "がっ"
    if base == "間":
        if text.endswith("いつの", 0, start) and text.startswith("に", end):
            return "ま"
        if (
            previous in {"その", "あの", "どの"}
            or (previous == "この" and not text.startswith(("、", "にわた"), end))
            or text.endswith(
                ("見ぬ", "知らぬ", "気づかぬ", "気付かぬ", "している", "する", "寝ている"), 0, start
            )
        ):
            return "あいだ"

    if base == "主" and text.startswith("に", end) and not previous:
        return "おも"
    if (
        base == "主"
        and text.startswith("として", end)
        and previous in {"", "は", "が", "を", "に", "、", "で", "と"}
    ):
        return "しゅ"

    if base == "呪い" and previous == "お":
        return "まじない"
    if (
        base == "話"
        and (previous.isdecimal() or previous in _VALUES)
        and not text.startswith(("す", "し合"), end)
    ):
        return "わ"
    if base == "種" and (
        text.startswith(
            ("をま", "を蒔", "を植", "を取", "を水", "を育", "から育", "から植", "が発芽"), end
        )
        or text.endswith(
            ("花の", "草の", "野菜の", "果物の", "悩みの", "話の", "スイカの", "りんごの"), 0, start
        )
    ):
        return "たね"
    if base == "色" and previous in {
        "文字",
        "背景",
        "肌",
        "空",
        "虹",
        "桃",
        "ローズ",
        "チーク",
        "水",
        "クリーム",
        "オレンジ",
        "灰",
        "緑",
        "べっこう",
    }:
        return "いろ"
    if base == "色" and (previous.isdecimal() or previous == "全"):
        return "しょく"
    if base == "峰" and previous == "最高":
        return "ほう"
    if base == "一" and (
        (previous == "第" and text.startswith("線", end))
        or text.startswith(("等賞", "等地", "等席", "品料理", "品目"), end)
    ):
        return "いっ"
    if (
        base == "一"
        and text.startswith(("塗り", "休み", "息", "晩", "つ", "口", "目で"), end)
        and not text.startswith("口座", end)
    ):
        return "ひと"
    if (
        base == "一"
        and text.startswith("品", end)
        and previous in {"の", "な", "い"}
        and not text.startswith(("品料理", "品目"), end)
    ):
        return "ひと"
    if (
        base == "品"
        and previous == "一"
        and text.endswith(("の一", "な一", "い一"), 0, start)
        and not text.startswith(("料理", "目"), end)
    ):
        return "しな"
    if base == "星" and re.search(
        r"(?:[一二三四五六七八九\d]|ひと|ふた|みっ|よっ|いつ)つ$", text[max(0, start - 3) : start]
    ):
        return "ぼし"
    if base == "柱" and previous.endswith("本") and previous[:-1] in _VALUES:
        return "ばしら"
    if base == "巻" and (previous.isdecimal() or previous in _VALUES):
        return "かん"
    if base == "付" and previous.endswith("日") and previous[:-1].isdecimal():
        return "づけ"
    if base == "夜" and text.endswith("十五", 0, start) and not text.startswith("連続", end):
        return "や"
    if base == "日本" and (
        text.startswith(
            (
                "そのもの",
                "ゆかり",
                "・",
                "だから",
                "なら",
                "らしい",
                "だけ",
                "でも",
                "から",
                "を",
                "では",
                "での",
            ),
            end,
        )
        or (end < len(text) and "ァ" <= text[end] <= "ヶ" and previous != "全")
    ):
        return "にほん"
    if (
        base == "話"
        and previous == "お"
        and text.startswith(("し", "を", "が", "に", "で", "は", "の", "も"), end)
    ):
        return "はなし"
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

    if base == "他" and (
        end == len(text) or text.startswith(("、", "に", "は", "も", "を", "と", "。"), end)
    ):
        return "ほか"
    if base == "言う" and reading == "ゆう":
        return "いう"
    if base == "島":
        if previous in {"石垣", "竹富", "八丈", "見附", "種子", "西表", "波照間", "阿嘉"}:
            return "じま"
        if previous in {"屋久", "大久野", "能古", "佐渡", "沖ノ", "友ヶ", "小豆", "奄美大", "淡路"}:
            return "しま"
    if base == "石仏" and not text.startswith(("駅", "町"), end):
        return "せきぶつ"

    if base == "頭文字" and not text.startswith(("D", "Ｄ"), end):
        return "かしらもじ"
    if base == "和名" and not text.startswith("類聚", end):
        return "わめい"
    if (
        base == "行っ"
        and reading == "いっ"
        and (
            (
                previous not in {"へ", "に", "まで", "も"}
                and text.startswith(("ております", "ており、", "ておりまし", "ておりません"), end)
            )
            or re.search(
                r"(?:活動|募集|販売|調査|手術|サービス|診察|訓練|制作|相談|診療|工事|検査|研究|作業|イベント|授業|修理|発表|供養|配信|予約|対応|開催|提供|運営|管理|受付|修繕|処理|治療|買取|配送|発送|支援|教育|指導|公演|公募)[をもは]$",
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
    text: str, tokens: list[tuple[int, str, str]], surname_ends: set[int] | None = None
) -> Iterator[tuple[int, str, str]]:
    boundaries = {start + len(base) for start, base, _ in tokens}
    numbers = {}
    for m in _LARGE.finditer(text):
        if m.end() in boundaries:
            numbers[m.start()] = (m[0], _large(int(m[1]), m[2]))
    for m in _NUMBER.finditer(text):
        raw, unit = m.groups()
        n = int(raw) if raw.isdecimal() else _VALUES.get(raw)
        if (
            unit == "分"
            and text.startswith("の", m.end())
            and not text.endswith(("徒歩", "車で", "歩いて", "約", "およそ"), 0, m.start())
            and not text.startswith(_MINUTE_CONTEXT, m.end())
        ) or (unit == "歳" and text.startswith("代", m.end())):
            continue
        if (
            raw in {"1", "１", "一"}
            and unit == "人"
            and (
                text.startswith("称", m.end())
                or (text.endswith("第", 0, m.start()) and text.startswith("者", m.end()))
                or (
                    text.startswith("前", m.end())
                    and not text.startswith(("前に", "前を", "前へ"), m.end())
                )
            )
        ):
            if m.end() in boundaries:
                numbers[m.start()] = (m[0], "いちにん")
            continue
        if unit == "通" and text.startswith(("り", "常", "信", "過"), m.end()):
            continue
        if raw.isdecimal() and len(raw) > 1 and raw[0] in "0０":
            continue
        if unit == "色" and not raw.isdecimal():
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
        elif base == "家" and surname_ends and start in surname_ends:
            reading = "け"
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
