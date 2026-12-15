import unicodedata
from pathlib import Path

import pytest
import unidic_lite

from puripuly_heart.core.overlay.furigana import japanese_readings
from puripuly_heart.core.readings.converter import ReadingConverter
from puripuly_heart.core.readings.resolution import resolve
from puripuly_heart.domain.readings import ReadingContext


@pytest.fixture(scope="module")
def converter():
    return ReadingConverter(Path(unidic_lite.DICDIR))


def guide(converter, text, language):
    runs = resolve(text, ReadingContext(target_language=language), frozenset({"ja", "zh", "ko"}))
    annotation, cacheable = converter.convert(text, runs)
    assert cacheable
    assert "".join(span.text for span in annotation.spans) == text
    return "".join(span.reading or span.text for span in annotation.spans)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("武田家", "たけだけ"),
        ("作家", "さっか"),
        ("私の家", "わたしのいえ"),
        ("七福神", "しちふくじん"),
        ("いつの間にか", "いつのまにか"),
        ("三泊", "さんぱく"),
        ("六件", "ろっけん"),
        ("1週間", "いっしゅうかん"),
        ("３か月", "さんかげつ"),
        ("３００万円", "さんびゃくまんえん"),
        ("１２．５万円", "１２．５まんえん"),
        ("1,000万円", "1,000まんえん"),
        ("先生方", "せんせいがた"),
        ("生配信", "なまはいしん"),
        ("いちご狩り", "いちごがり"),
        ("手作り", "てづくり"),
        ("予約も行っています", "よやくもおこなっています"),
        ("彼も行っています", "かれもいっています"),
        ("二票", "にひょう"),
        ("一歩", "いっぽ"),
        ("今何時？", "いまなんじ？"),
        ("何時がいい？", "なんじがいい？"),
        ("何時頃に集合？", "なんじごろにしゅうごう？"),
        ("今日一日", "きょういちにち"),
        ("一日おき", "いちにちおき"),
        ("一人前", "いちにんまえ"),
        ("第一人者", "だいいちにんしゃ"),
        ("料理好き", "りょうりずき"),
        ("四つ星ホテル", "よっつぼしホテル"),
        ("一緒に遊びませんか？", "いっしょにあそびませんか？"),
        ("日本の方ですか", "にほんのかたですか"),
        ("日本の方が好き", "にほんのほうがすき"),
        ("睡眠不足", "すいみんぶそく"),
        ("屋久島", "やくしま"),
        ("八丈島", "はちじょうじま"),
        ("1分の動画", "いっぷんのどうが"),
        ("三分の一", "さんぶんのいち"),
        ("その間に", "そのあいだに"),
        ("御柱祭", "おんばしらさい"),
        ("頭文字", "かしらもじ"),
        ("洗濯物", "せんたくもの"),
        ("私は日本にいます", "わたしはにほんにいます"),
        ("私生活", "しせいかつ"),
        ("日本一", "にっぽんいち"),
        ("何してる？", "なにしてる？"),
        ("何か月", "なんかげつ"),
        ("何も聞こえない", "なにもきこえない"),
        ("空の箱", "からのはこ"),
        ("空の色", "そらのいろ"),
        ("人気のない道", "ひとけのないみち"),
        ("人気の店", "にんきのみせ"),
        ("窓が開く", "まどがあく"),
        ("本を開く", "ほんをひらく"),
        ("気に入った", "きにいった"),
        ("株式会社", "かぶしきがいしゃ"),
        ("お風呂", "おふろ"),
        ("露天風呂", "ろてんぶろ"),
        ("誕生日", "たんじょうび"),
        ("日曜日", "にちようび"),
        ("月曜日", "げつようび"),
        ("何曜日", "なんようび"),
        ("六回", "ろっかい"),
        ("三階", "さんがい"),
        ("六個", "ろっこ"),
        ("十冊", "じゅっさつ"),
        ("八歳", "はっさい"),
        ("三杯", "さんばい"),
        ("お父さん", "おとうさん"),
        ("お母さん", "おかあさん"),
        ("母の日", "ははのひ"),
        ("お祖父ちゃん", "おじいちゃん"),
        ("お祖母ちゃん", "おばあちゃん"),
        ("お兄ちゃん", "おにいちゃん"),
        ("お姉さん", "おねえさん"),
        ("叔父さん", "おじさん"),
        ("お叔母さん", "おばさん"),
        ("お家", "おうち"),
        ("お家騒動", "おいえそうどう"),
        ("お菓子", "おかし"),
        ("和菓子", "わがし"),
        ("一昨日", "おととい"),
        ("明後日", "あさって"),
        ("一年中", "いちねんじゅう"),
        ("ご予約の方", "ごよやくのかた"),
        ("私の方へ", "わたしのほうへ"),
        ("参加者の方へ", "さんかしゃのかたへ"),
        ("初めての方", "はじめてのかた"),
        ("好きな方がいい", "すきなほうがいい"),
        ("朝の方が早い", "あさのほうがはやい"),
        ("読み方", "よみかた"),
        ("研究を行っている", "けんきゅうをおこなっている"),
        ("学校に行っております", "がっこうにいっております"),
        ("日本全国", "にほんぜんこく"),
        ("日本銀行", "にっぽんぎんこう"),
        ("日本映画", "にほんえいが"),
        ("社会人", "しゃかいじん"),
        ("世界中", "せかいじゅう"),
        ("食事中", "しょくじちゅう"),
        ("友達作り", "ともだちづくり"),
        ("腕時計", "うでどけい"),
        ("御礼", "おれい"),
        ("１日目", "いちにちめ"),
        ("１日中", "いちにちじゅう"),
        ("1日2回", "いちにちにかい"),
        ("１日間", "いちにちかん"),
        ("二日間", "ふつかかん"),
        ("３月１日", "さんがつついたち"),
        ("月〜金", "げつ〜きん"),
        ("4日（月）", "よっか（げつ）"),
        ("日本人ですか？", "にほんじんですか？"),
        ("中国人と韓国人", "ちゅうごくじんとかんこくじん"),
        ("日本人形", "にほんにんぎょう"),
        ("日本 人", "にっぽん にん"),
        ("四月一日", "しがつついたち"),
        ("４月１日", "しがつついたち"),
        ("九月二十日", "くがつはつか"),
        ("一日中", "いちにちじゅう"),
        ("一日だけ", "いちにちだけ"),
        ("七月七日", "しちがつなのか"),
        ("4時半", "よじはん"),
        ("十九時", "じゅうくじ"),
        ("三分後", "さんぷんご"),
        ("6分間", "ろっぷんかん"),
        ("十分です", "じゅうぶんです"),
        ("五月さん", "さつきさん"),
        ("一本", "いっぽん"),
        ("二本", "にほん"),
        ("三本", "さんぼん"),
        ("三本さん", "みもとさん"),
        ("一匹", "いっぴき"),
        ("四人", "よにん"),
        ("一週間", "いっしゅうかん"),
        ("二十歳", "はたち"),
        ("２０歳代", "２０さいだい"),
        ("二本松", "にほんまつ"),
        ("四月一日に会おう", "しがつついたちにあおう"),
    ],
)
def test_japanese_guides_agree(converter, text, expected):
    parts = japanese_readings(text, "ja")
    assert "".join(s.text for s in parts) == text
    assert "".join(s.reading or s.text for s in parts) == expected
    assert guide(converter, text, "ja") == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("你說得對", "nǐshuōdeduì"),
        ("我得去", "wóděiqù"),
        ("得到", "dédào"),
        ("看一下", "kànyíxià"),
        ("想一想", "xiǎngyixiǎng"),
        ("第一名", "dìyīmíng"),
        ("不会", "búhuì"),
        ("你好！一楼", "níhǎo！yìlóu"),
        ("你，好", "nǐ，hǎo"),
        ("你A好", "nǐAhǎo"),
        ("你🎧好", "nǐ🎧hǎo"),
        ("你可以", "nǐkéyǐ"),
        ("我很好", "wǒhénhǎo"),
        ("朋友们", "péngyoumen"),
        ("慢慢地走", "mànmàndezǒu"),
        ("地铁", "dìtiě"),
        ("乾坤", "qiánkūn"),
        ("乾淨", "gānjìng"),
        ("沈先生", "shěnxiānsheng"),
        ("沈默", "chénmò"),
        ("看得了", "kàndeliǎo"),
        ("你看得懂嗎", "nǐkàndedǒngma"),
        ("一只猫", "yìzhīmāo"),
        ("一片云", "yípiànyún"),
        ("我们可以一起玩吗", "wǒmenkéyǐyìqǐwánma"),
        ("我們可以一起玩嗎", "wǒmenkéyǐyìqǐwánma"),
        ("銀行行長", "yínhánghángzhǎng"),
        ("重慶", "chóngqìng"),
        ("音樂", "yīnyuè"),
        ("銀行A银行", "yínhángAyínháng"),
        ("快樂", "kuàilè"),
        ("髮", "fà"),
        ("旅行", "lǚxíng"),
    ],
)
def test_mandarin_preserves_original_script(converter, text, expected):
    assert guide(converter, text, "zh") == expected


@pytest.mark.parametrize("language", ["ko", "auto"])
def test_decomposed_korean_keeps_offsets(converter, language):
    text = "🎧 " + unicodedata.normalize("NFD", "같이") + "! 서울"
    assert guide(converter, text, language) == "🎧 gachi! seoul"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("신문로", "sinmunno"),
        ("삼죽면", "samjuk-myeon"),
        ("인왕리", "inwang-ri"),
        ("신라", "silla"),
        ("판단력", "pandannyeok"),
        ("다운로드", "daunnodeu"),
        ("온라인", "onnain"),
        ("붙여넣기", "bucheoneoki"),
        ("닭고기", "dakgogi"),
        ("겉옷", "geodot"),
        ("값어치", "gabeochi"),
        ("지하철역", "jihacheollyeok"),
        ("같이할래요", "gachihallaeyo"),
        ("가져가다", "gajeogada"),
        ("수학여행에서는", "suhangnyeohaeng-eseoneun"),
        ("갇히다", "gachida"),
        ("닫히다", "dachida"),
        ("굳히다", "guchida"),
        ("잡혀", "japyeo"),
        ("입히다", "ipida"),
        ("막히다", "makida"),
        ("같이", "gachi"),
        ("꽃잎", "kkonnip"),
        ("알약", "allyak"),
        ("담요", "damnyo"),
        ("청담요양원", "cheongdamyoyang-won"),
        ("서울역", "seoullyeok"),
        ("학여울", "hangnyeoul"),
        ("깻잎", "kkaennip"),
        ("한여름", "hannyeoreum"),
    ],
)
def test_korean_sound_changes(converter, text, expected):
    for form in ("NFC", "NFD"):
        assert guide(converter, unicodedata.normalize(form, text), "ko") == expected


@pytest.mark.parametrize(
    "language,text,expected",
    [
        ("ja", "久石譲", "ひさいしじょう"),
        ("ja", "与那国島", "よなぐにじま"),
        ("zh", "她掺了水", "tāchānleshuǐ"),
        ("zh", "她摻了水", "tāchānleshuǐ"),
        ("ko", "수학여행", "suhangnyeohaeng"),
        ("ko", "물엿을", "mullyeoseul"),
        ("ko", "출산율", "chulsanyul"),
    ],
)
def test_specialized_guides(converter, language, text, expected):
    assert guide(converter, text, language) == expected
    if language == "ja":
        assert "".join(x.reading or x.text for x in japanese_readings(text, "ja")) == expected


def test_missing_correction_table(converter, monkeypatch, tmp_path):
    from puripuly_heart.core.readings import context

    monkeypatch.setattr(context, "__file__", str(tmp_path / "core" / "readings" / "context.py"))
    context.corrections.cache_clear()
    try:
        assert guide(converter, "久石譲", "ja") == "ひさいしゆずる"
        assert guide(converter, "银行", "zh") == "yínháng"
        assert guide(converter, "물엿", "ko") == "muryeot"
    finally:
        context.corrections.cache_clear()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("音楽に詳しい方にお願いします。", "おんがくにくわしいかたにおねがいします。"),
        ("右の方へ。", "みぎのほうへ。"),
        ("赤い実がなる。", "あかいみがなる。"),
        ("交渉を行った。", "こうしょうをおこなった。"),
        ("歩いて行った。", "あるいていった。"),
        ("富士川の水", "ふじがわのみず"),
        ("空の色を見る。", "そらのいろをみる。"),
    ],
)
def test_compact_japanese_context(converter, text, expected):
    assert guide(converter, text, "ja") == expected
    assert "".join(x.reading or x.text for x in japanese_readings(text, "ja")) == expected


def test_compact_fallback(monkeypatch, tmp_path):
    from puripuly_heart.core.readings import compact

    monkeypatch.setattr(compact, "__file__", str(tmp_path / "core" / "readings" / "compact.py"))
    compact.models.cache_clear()
    try:
        assert compact.choose("赤い実がなる。", 2, "実", "じつ") == "じつ"
        (tmp_path / "data").mkdir()
        (tmp_path / "data" / "ja_context.json.gz").write_bytes(b"partial")
        compact.models.cache_clear()
        assert compact.choose("赤い実がなる。", 2, "実", "じつ") == "じつ"
    finally:
        compact.models.cache_clear()
