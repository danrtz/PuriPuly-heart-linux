from __future__ import annotations

import asyncio
import json
import signal
from dataclasses import replace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import flet as ft
import httpx
import pytest

from puripuly_heart.app.ports.settings_view import ConversationAssistSettingsIntent
from puripuly_heart.app.services.settings.settings_application import (
    materialize_immediate_settings_intent,
    overlay_settings_snapshot,
)
from puripuly_heart.app.wiring.wiring_overlay_factory import (
    overlay_runtime_intent_from_vnext,
    resolve_overlay_config,
)
from puripuly_heart.config.assist_preferences import AssistPreferences
from puripuly_heart.config.overlay_calibration import OverlayCalibration
from puripuly_heart.config.settings_vnext.facade import load_vnext_settings, save_vnext_settings
from puripuly_heart.config.settings_vnext.schema import AppSettingsVNext
from puripuly_heart.core.local_translation.priority import TranslationPriority
from puripuly_heart.core.overlay.conversation_assist import (
    ConversationAssist,
    LocalReplyModel,
    _parse,
)
from puripuly_heart.core.overlay.presenter import OverlayPresenter
from puripuly_heart.core.overlay.protocol import OverlayPresentationSnapshot, ReplyOption
from puripuly_heart.core.overlay.reply_context import (
    ReplyMemory,
    conversation_mood,
    distinct,
    focused_dialogue,
    japanese_tip,
    matches_script,
    mood,
    reply_style,
    starter,
    unconfirmed_time,
)
from puripuly_heart.core.overlay.sink import (
    PeerCaptionLineage,
    PeerCaptionRevision,
    SelfActiveUpdate,
    SelfTranscriptFinal,
    TranslationFinal,
    TranslationStreamUpdate,
)
from puripuly_heart.domain.models import SpeakerAssignment, SpeakerAttribution, SpeakerKey
from puripuly_heart.ui.desktop_overlay_surface import renderer
from puripuly_heart.ui.views.settings import SettingsView


def peer(seq, text):
    return TranslationFinal(
        event_id=str(seq),
        seq=seq,
        utterance_id=uuid4(),
        channel="peer",
        created_at=seq,
        text="Want to play?",
        source_text=text,
        source_language="ja",
        target_language="en",
    )


def spoken(seq, text):
    return SelfTranscriptFinal(
        event_id=str(seq),
        seq=seq,
        utterance_id=uuid4(),
        channel="self",
        created_at=seq,
        text=text,
        source_language="en",
        target_language="ja",
    )


class PendingModel:
    def __init__(self):
        self.started = asyncio.Event()
        self.ready = asyncio.Event()
        self.requests = []
        self.closed = False

    async def start(self):
        pass

    async def generate(self, turns, reply, meaning):
        self.requests.append((turns, reply, meaning))
        self.started.set()
        await self.ready.wait()
        return (ReplyOption("何時？", "なんじ？", "What time?"),)

    async def close(self):
        self.closed = True


def test_overlay_setting_round_trip_and_default(tmp_path):
    settings = AppSettingsVNext()
    view = SettingsView()
    view._overlay_snapshot = overlay_settings_snapshot(settings)
    assert not view._overlay_snapshot.conversation_assist
    events = []
    view.on_settings_changed = events.append
    view._on_assist_click(None)
    assert events == [ConversationAssistSettingsIntent(True)]
    updated = materialize_immediate_settings_intent(settings, events[0])
    prefs = AssistPreferences("guitar", "intermediate", "friendly", False)
    view._save_reply_profile(prefs)
    assert events[-1] == ConversationAssistSettingsIntent(True, prefs)
    assert view._reply_profile_dialog().content.content.controls[1].value == "guitar"
    updated = materialize_immediate_settings_intent(updated, events[-1])
    path = tmp_path / "settings.json"
    assert save_vnext_settings(path, updated).ok
    loaded = load_vnext_settings(path).settings
    for target in ("steamvr", "desktop"):
        runtime = overlay_runtime_intent_from_vnext(loaded, enabled=True)
        assert resolve_overlay_config(replace(runtime, target=target)).conversation_assist
        assert resolve_overlay_config(replace(runtime, target=target)).assist_preferences == prefs
    view._on_assist_click(None)
    assert events[-1] == ConversationAssistSettingsIntent(False)
    assert (
        materialize_immediate_settings_intent(loaded, events[-1]).intent.overlay.assist_preferences
        == prefs
    )


async def test_caption_does_not_wait_for_replies_and_toggle_clears_them():
    model = PendingModel()
    p = OverlayPresenter(OverlayCalibration(), conversation_assist=True)
    p._assist = ConversationAssist(p._refresh_assist, model)
    try:
        await asyncio.wait_for(p.emit(peer(1, "一緒に遊ぶ？")), 1)
        assert p.snapshot().blocks[0].primary_text == "Want to play?"
        assert not p.snapshot().blocks[0].reply_options
        expires = p.snapshot_expirations()
        await asyncio.wait_for(model.started.wait(), 2)
        model.ready.set()
        await p._assist._job
        snapshot = OverlayPresentationSnapshot.from_dict(p.snapshot().to_dict())
        assert snapshot.blocks[0].reply_options[0].text == "何時？"
        assert p.snapshot_expirations() == expires
        plan = renderer.build_desktop_caption_plan(snapshot)
        surface = renderer._build_retained_desktop_caption_surface(
            ft, plan, empty_lock_label="", on_empty_lock=None, preview=False
        )
        assert surface.reply_rail.visible
        await p.update_display_preferences(
            show_translation=True, show_peer_original=True, conversation_assist=False
        )
        assert not p.snapshot().blocks[0].reply_options and model.closed
        renderer._apply_retained_desktop_caption_plan(
            ft, surface, renderer.build_desktop_caption_plan(p.snapshot()), empty_lock_label=""
        )
        assert not surface.reply_rail.visible and surface.reply_rail.content is None
    finally:
        await p.close()


async def test_real_turns_replace_interrupted_suggestions():
    model = PendingModel()
    published = []

    async def publish():
        published.append(True)

    assist = ConversationAssist(publish, model)
    try:
        first = peer(1, "ゲームする？")
        assist.observe(first)
        await asyncio.wait_for(model.started.wait(), 2)
        old = assist._job
        assist.observe(
            SelfActiveUpdate(
                event_id="2",
                seq=2,
                utterance_id=uuid4(),
                channel="self",
                created_at=2,
                occupant_key="self:2",
                text="I like building cities.",
                caption_complete=True,
            )
        )
        await asyncio.gather(old, return_exceptions=True)
        assert old.cancelled() and not published
        model.ready.set()
        second = replace(peer(3, "それ、面白そう。"), text="That sounds fun.")
        assist.observe(second)
        await assist._job
        assert model.requests[-1] == (
            [
                ("peer", "ゲームする？"),
                ("me", "I like building cities."),
                ("peer", "それ、面白そう。"),
            ],
            "ja",
            "en",
        )
        assert not assist.options_for(first.utterance_id)
        assert assist.options_for(second.utterance_id)
        assist.observe(spoken(4, "Minecraft"))
        assert not assist.options_for(second.utterance_id)
        assert all(words != "何時？" for _, words in assist._turns.values())
        for seq in range(5, 30):
            assist.observe(spoken(seq, "a" * 200))
        assist.observe(peer(31, "まだ？"))
        await assist._job
        assert len(assist._turns) <= 14
        assert sum(len(s) for _, s in model.requests[-1][0]) <= 1000
        assist._last -= 121
        assist.observe(peer(32, "こんにちは"))
        await assist._job
        assert model.requests[-1][0] == [("peer", "こんにちは")]
        assist.reset()
        assert not assist._turns and assist._idle is None
    finally:
        await assist.close()


async def test_disabled_or_unknown_language_and_missing_worker_never_block_captions():
    model = PendingModel()
    model.start = AsyncMock(side_effect=FileNotFoundError)
    p = OverlayPresenter(OverlayCalibration())
    try:
        await p.emit(peer(1, "ゲームする？"))
        assert p._assist is None
        p._assist = ConversationAssist(p._refresh_assist, model)
        await p.update_display_preferences(
            show_translation=True, show_peer_original=True, conversation_assist=True
        )
        await p.emit(replace(peer(2, "映画を見る。"), source_language="auto"))
        assert p._assist._job is None
        p.reset_scene()
        await p.emit(replace(peer(3, "見て。"), text="Look."))
        await p._assist._job
        assert not model.requests and model.closed
        assert any(b.primary_text == "Look." for b in p.snapshot().blocks)
        assert all(not b.reply_options for b in p.snapshot().blocks)
    finally:
        await p.close()


async def test_pause_question_is_cancelled_by_new_speech(monkeypatch):
    monkeypatch.setattr("puripuly_heart.core.overlay.conversation_assist._QUIET_SECONDS", 0.50)
    model = PendingModel()
    model.generate = AsyncMock(
        return_value=(
            ReplyOption("好啊", "hǎo a", "Great"),
            ReplyOption("不错", "bú cuò", "Nice"),
            ReplyOption("去哪？", "qù nǎ", "Where to?"),
        )
    )
    posted = []
    ready = asyncio.Event()

    async def publish():
        posted.append(len(assist.options_for(assist._current)))
        ready.set()

    assist = ConversationAssist(publish, model)
    try:
        assist.observe(replace(peer(1, "去玩。"), source_language="zh-CN"))
        await asyncio.wait_for(ready.wait(), 1)
        assert posted == [2]
        delayed = assist._job
        assist.observe(spoken(2, "Let's go."))
        await asyncio.gather(delayed, return_exceptions=True)
        assert delayed.cancelled() and posted == [2]
        assist.observe(replace(peer(3, "一起玩。"), source_language="zh-CN"))
        await assist._job
        assert posted == [2, 2, 3]
        assist.configure(AssistPreferences(quiet_followup=False))
        assist.observe(replace(peer(4, "一起玩。"), source_language="zh-CN"))
        await assist._job
        assert posted == [2, 2, 3, 3]
    finally:
        await assist.close()


def test_assist_multilingual_readings_and_unverified_biography():
    assert _parse("ギター|Guitar", "ja")[0].pronunciation == "ぎたー"
    assert "hǎo" in _parse("好啊|Okay", "zh")[0].pronunciation
    assert "annyeong" in _parse("안녕하세요|Hi", "ko")[0].pronunciation
    assert _parse("D’accord|Okay", "fr")[0].pronunciation == ""
    assert not _parse("東京に住んでいます|I live in Tokyo.\n二十歳です|I'm 20", "ja")
    assert not _parse("他の曜日も大丈夫だよ|Other days are fine too.", "ja")
    assert not _parse("我做拉面啦|I made ramen", "zh")
    assert _parse("すごいね！すごいね|Amazing!", "ja")[0].text == "すごいね！"


def test_structured_options_ignore_placeholders_duplicates_and_bad_lines():
    text = "1. 何時がいい？|What time?\n何時がいい？|When?\n〇〇です|XX\nnote\n3時なら|At three.\nいいよ|Sure.\nええ|Yes."
    options = _parse(text, "ja")
    assert len(options) == 3 and options[0].pronunciation == "なんじがいい？"
    assert options[1].text == "3時なら"


def test_nested_translation_always_resumes_worker():
    p = TranslationPriority()
    worker = Mock()
    p.register(worker)
    with pytest.raises(RuntimeError), p.foreground():
        with p.foreground():
            raise RuntimeError()
    assert [c.args[0] for c in worker.send_signal.call_args_list] == [
        signal.SIGSTOP,
        signal.SIGCONT,
    ]
    p.unregister(worker)


class StreamingModel(PendingModel):
    def __init__(self):
        super().__init__()
        self.calibration = {}
        self.explaining = asyncio.Event()

    async def stream(self, turns, reply, meaning):
        self.requests.append((turns, reply, meaning))
        yield ReplyOption("楽しそうですね", "たのしそうですね", "That sounds fun.")
        self.started.set()
        await self.ready.wait()
        yield ReplyOption("楽しそうですね！", "たのしそうですね！", "That sounds fun!")
        yield ReplyOption("どこに行く？", "どこにいく？", "Where shall we go?")

    async def explain(self, row, reply, meaning):
        self.explaining.set()
        await self.ready.wait()
        return "A gentle reaction."


def preview(event):
    return TranslationStreamUpdate(
        event_id="preview",
        seq=0,
        utterance_id=event.utterance_id,
        channel="peer",
        created_at=0,
        source_text=event.source_text,
        source_language="ja",
        target_language="en",
        text="Want",
    )


async def test_prefetch_is_invisible_until_confirmation_and_streams_unique_rows():
    model = StreamingModel()
    publish = AsyncMock()
    service = ConversationAssist(publish, model)
    event = peer(1, "一緒に遊ぶ？")
    try:
        service.observe(preview(event))
        await asyncio.wait_for(model.started.wait(), 2)
        assert service.examples() == () and not service.options_for(event.utterance_id)
        publish.assert_not_awaited()
        service.observe(event)
        assert len(service.options_for(event.utterance_id)) == 1
        model.ready.set()
        await service._job
        assert len(service.options_for(event.utterance_id)) == 2
        assert len(model.requests) == 1
        publish.assert_awaited_once()
    finally:
        await service.close()


async def test_corrected_source_cancels_speculation_and_new_speech_stops_explanation():
    model = StreamingModel()
    service = ConversationAssist(AsyncMock(), model)
    event = peer(1, "遊ぼう")
    try:
        service.observe(preview(event))
        await asyncio.wait_for(model.started.wait(), 2)
        initial = service._job
        event = replace(event, source_text="映画を見よう")
        service.observe(event)
        assert not service.examples()
        model.ready.set()
        await service._job
        assert initial.cancelled()
        assert model.requests[-1][0] == [("peer", event.source_text)]
        example = service.examples()[0]
        model.ready.clear()
        task = asyncio.create_task(service.explain(example))
        await asyncio.wait_for(model.explaining.wait(), 1)
        service.observe(spoken(2, "Okay"))
        assert await task == "" and not service._explanations
        model.ready.set()
        assert await service.explain(example) == "A gentle reaction."
        assert service.adjust("ja", -1) == -1 and not service._explanations
        assert service.adjust("ko", 1) is None and model.calibration == {"ja": -1}
        service._last -= 121
        service.observe(spoken(3, "New room"))
        assert not service.examples() and not service._cache
        assert not await service.explain(example)
    finally:
        await service.close()


async def test_only_distinct_spoken_matches_raise_adaptive_difficulty():
    model = StreamingModel()
    model.ready.set()
    service = ConversationAssist(AsyncMock(), model)
    try:
        service.observe(peer(1, "遊ぼう"))
        await service._job
        for i in range(2, 7):
            service.observe(replace(spoken(i, "楽しそうですね"), source_language="ja"))
        assert not model.calibration
        for i, word in enumerate(("また会いましょう", "一緒に行きたいです"), 7):
            service._examples[uuid4()] = ("ja", "en", (ReplyOption(word, "", "Example"),))
            service.observe(replace(spoken(i, word), source_language="ja"))
        assert model.calibration == {"ja": 1}
        service.configure(AssistPreferences(level="beginner"))
        assert service.adjust("ja", 1) is None
    finally:
        await service.close()


def test_recall_is_bounded_scoped_anonymous_and_does_not_guess():
    memory = ReplyMemory()
    key = SpeakerKey("test", "room", "secret-id")
    attribution = SpeakerAttribution("identified", key, "test", "room")
    one = memory.speaker(SpeakerAssignment(attribution))
    two = memory.speaker(
        SpeakerAssignment(replace(attribution, key=replace(key, local_speaker_id="second")))
    )
    assert one != two and one != "peer"
    assert memory.speaker(SpeakerAssignment(replace(attribution, state="mixed"))) == "peer"
    assert memory.speaker(SpeakerAssignment(replace(attribution, speaker_scope_id="new"))) == "peer"
    for i in range(80):
        memory.remember(uuid4(), "me", f"unrelated remark {i}")
    memory.remember(uuid4(), one, "A castle in Minecraft")
    memory.remember(uuid4(), two, "A village in Minecraft")
    for _ in range(14):
        memory.remember(uuid4(), "me", "okay")
    context = memory.context(uuid4(), one, "Remember Minecraft?")
    assert len(memory.recent) == 14 and len(memory.earlier) == 50
    assert ("earlier " + one, "A castle in Minecraft") in context
    assert "village" not in str(context) and "secret-id" not in str(context)
    assert len(context) <= 18
    assert "castle" not in str(memory.context(uuid4(), "peer", "Remember Minecraft?"))
    memory.clear()
    assert not memory.earlier and not memory.recent and not memory._labels


def test_language_tone_privacy_and_avoid_echoes():
    assert mood("悲しいな笑") == "support"
    assert mood("また迷子？笑") == "banter"
    assert mood("お時間をいただきありがとうございます") == "formal"
    assert "秘密" in starter("どこに住んでる？", "ja", "en", "auto")
    assert not starter("どこに住んでる？", "ja", "fr", "auto")
    assert not starter("寂しくないよ", "ja", "en", "auto")
    assert not matches_script("이건ですね", "ko")
    assert not distinct(ReplyOption("何時ならいい？", "", "When?"), (), "何時がいい？")
    assert not distinct(ReplyOption("いいね", "", "Let's play!"), (), "遊ぼう", "Let's play.")


def test_schedule_and_japanese_study_notes():
    assert unconfirmed_time("土曜の午後なら大丈夫|Saturday afternoon works.", "Saturday.")
    assert unconfirmed_time("四時で大丈夫|Four works.", "Saturday after 3 pm.")
    assert not unconfirmed_time(
        "午後三時以降なら大丈夫|After 3 pm is fine.", "Saturday after 3 pm."
    )
    assert "楽しい" in japanese_tip("楽しそうですね。")
    assert not japanese_tip("面白い！")


async def test_explain_limits_model_to_selected_example_and_reuses_local_notes():
    model = LocalReplyModel()
    row = ReplyOption("Salut", "", "Hi")
    observed = []

    async def lines(system, body, limit):
        observed.append(body)
        yield "Salut means hi. Use it with friends. Extraneous detail."

    model._lines = lines
    explanation = await model.explain(row, "fr", "en")
    assert explanation == "Salut means hi. Use it with friends."
    assert observed == [{"phrase": "Salut", "gloss": "Hi"}]
    assert "楽しそう" in await model.explain(ReplyOption("楽しそう", "", "Looks fun"), "ja", "en")
    assert len(observed) == 1


async def test_local_stream_decodes_complete_rows_and_rejects_conflicting_times():
    model = LocalReplyModel()

    async def handle(request):
        body = json.loads(request.content)
        assert body["stream"] and "grammar" in body
        parts = [
            "もっと早い時間でも大丈夫|Earlier is fine.\nいい",
            "ですね|Sounds good.\n途中|Partial",
        ]
        lines = []
        for part in parts:
            data = {"choices": [{"delta": {"content": part}}]}
            lines.append("data: " + json.dumps(data))
        return httpx.Response(
            200,
            text="\n\n".join(
                lines + ['data: {"choices":[{"finish_reason":"length"}]}', "data: [DONE]"]
            ),
        )

    model._client = httpx.AsyncClient(
        transport=httpx.MockTransport(handle), base_url="http://localhost"
    )
    try:
        rows = await model.generate(
            [("me", "Saturday after 3 pm."), ("peer", "何時がいい？")], "ja", "en"
        )
        assert [r.text for r in rows] == ["予定を確認してみるね", "いいですね"]
    finally:
        await model.close()


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("一人にしてほしい", "space"),
        ("今日はそっとしてほしい", "space"),
        ("もうその話はやめてください", "boundary"),
        ("今は話したくない笑", "boundary"),
        ("そろそろ寝るね", "farewell"),
        ("また落ちた、最高だね笑", "frustration"),
        ("そのアバター可愛いね", "compliment"),
        ("アップデートした？", "neutral"),
        ("寂しくないよ", "neutral"),
        ("今日は一人にしないで", "neutral"),
        ("I need some space", "space"),
        ("No quiero hablar de eso", "boundary"),
        ("혼자 있고 싶어", "space"),
        ("晚安", "farewell"),
    ],
)
def test_social_cues(source, expected):
    assert mood(source) == expected


@pytest.mark.parametrize(
    ("source", "cue"),
    [
        ("少し一人にしてください", "わかりました"),
        ("それ以上聞かないで", "わかった"),
        ("もう一度言ってくれる？", "言うね"),
        ("声の音量どうかな？", "マイクテスト"),
        ("本名を教えて", "秘密"),
    ],
)
async def test_japanese_private_fallbacks_are_readable_and_without_probing(source, cue):
    model = LocalReplyModel()
    rows = await model.generate([("peer", source)], "ja", "en")
    assert rows and cue in rows[0].text
    assert all(row.meaning and "？" not in row.text and "?" not in row.meaning for row in rows)


async def test_same_evening_invitation_follows_self_and_ignores_other_speaker():
    model = LocalReplyModel()
    question = ("peer1", "今晩一緒に遊びませんか？")
    refusal = "Sorry, I can't play tonight."
    rows = await model.generate([("me", refusal), question], "ja", "en")
    assert rows and rows[0].text == "すみません、今夜は難しいです"
    assert not any(
        "難しい" in r.text for r in await model.generate([("peer2", refusal), question], "ja", "en")
    )
    assert not any(
        "難しい" in r.text
        for r in await model.generate(
            [("me", refusal), ("me", "Actually I can play."), question], "ja", "en"
        )
    )


async def test_boundary_overrides_playful_style_and_filters_model_questions_in_other_languages():
    model = LocalReplyModel(AssistPreferences(style="playful"))

    async def lines(system, body, limit, **kwargs):
        assert "No questions" in system and "playful" not in system
        yield "Pourquoi ?|Why?"
        yield "D'accord.|Okay."

    model._lines = lines
    rows = await model.generate([("peer", "Pas envie d'en parler.")], "fr", "en")
    assert [r.text for r in rows] == ["D'accord."]


def test_compliments_and_teasing_preserve_point_of_view():
    assert "ありがとう" in starter("そのアバター可愛いね", "ja", "en", "auto")
    assert "バレ" in starter("また迷子？笑", "ja", "en", "auto")
    assert not distinct(
        ReplyOption("ありがとう", "", "Thanks"),
        (ReplyOption("ありがとう、うれしい！", "", "Thanks, I'm glad."),),
        "その服いいね",
    )


async def test_repeated_request_for_space_keeps_an_appropriate_option():
    service = ConversationAssist(AsyncMock(), LocalReplyModel())
    service._model.start = AsyncMock()
    try:
        for n in range(2):
            event = peer(n + 1, "ちょっと一人にしてほしい")
            service.observe(event)
            await service._job
            assert service.options_for(event.utterance_id)[0].text == "わかった、またね"
    finally:
        await service.close()


async def test_japanese_praise_is_not_an_invitation_to_correct_the_other_speaker():
    model = LocalReplyModel()
    rows = await model.generate([("peer", "日本語すごく上手だね！")], "ja", "en")
    assert "ありがとう" in rows[0].text
    assert not any("勉強" in r.text for r in rows)
    assert not await model.generate([("peer", "日本語が上手になりたい")], "ja", "en")
    assert mood("このカレー辛いね") == "neutral"


async def test_personal_question_excludes_reversed_english_gloss():
    model = LocalReplyModel(AssistPreferences(interests="guitar"))

    async def lines(system, body, limit, **kwargs):
        yield "ギターも弾きますね|You play guitar too."
        yield "ギターを弾くよ|I play guitar."
        yield "そっちは？|You?"

    model._lines = lines
    rows = await model.generate([("peer", "休みの日は何してる？")], "ja", "en")
    assert [row.meaning for row in rows] == ["I play guitar.", "You?"]


@pytest.mark.parametrize(
    ("text", "tone"),
    [
        ("ごめん、待たせちゃった", "apology"),
        ("一緒に遊ばない？", "invitation"),
        ("その子とは遊ばない", "neutral"),
        ("試験に受かったよ！", "milestone"),
        ("試験に受かった？", "neutral"),
        ("座ってもいいですか？", "permission"),
        ("この夕焼け、綺麗だね", "shared"),
        ("今日は疲れちゃった", "tired"),
        ("疲れたら言ってね", "neutral"),
        ("電車が遅れてる", "neutral"),
        ("Me voy, hasta mañana.", "farewell"),
        ("不好意思，我来晚了。", "apology"),
        ("늦어서 미안해", "apology"),
        ("J’ai enfin réussi !", "milestone"),
    ],
)
def test_spoken_intent(text, tone):
    assert mood(text) == tone


def test_register_only_carries_between_short_turns_of_identified_speaker():
    previous = ("peer1", "よろしくお願いします")
    assert reply_style([previous, ("me", "Hello"), ("peer1", "また今度")], "auto") == "polite"
    assert reply_style([previous, ("peer2", "また今度")], "auto") == "auto"
    assert reply_style([previous, ("peer1", "また今度だね")], "auto") == "auto"
    assert reply_style([("peer", previous[1]), ("peer", "また今度")], "auto") == "auto"
    assert reply_style([previous, ("peer1", "また今度")], "playful") == "playful"


async def test_register_and_modesty_are_choices():
    model = LocalReplyModel()
    choices = await model.generate([("peer", "日本語上手だね！")], "ja", "en")
    assert "まだまだだけどね" in choices[0].text
    assert any("まだまだ" not in x.text for x in choices)
    formal = await model.generate([("peer1", "日本語お上手ですね")], "ja", "en")
    assert formal and "ございます" in formal[0].text
    assert not starter("明日一緒に遊ばない？", "ja", "es", "auto")
    assert "何時" not in starter("明日三時に一緒に遊ばない？", "ja", "en", "auto")


async def test_exit_is_not_an_interview():
    model = LocalReplyModel()

    async def lines(system, body, limit, **kwargs):
        assert "No questions" in system
        yield "¿Y mañana qué hacemos?|What shall we do tomorrow?"
        yield "Descansa, nos vemos.|Sleep well, see you."

    model._lines = lines
    rows = await model.generate([("peer", "Hasta mañana.")], "es", "en")
    assert [r.text for r in rows] == ["Descansa, nos vemos."]


@pytest.mark.parametrize(
    "cue",
    [
        "うんうん。",
        "えっと…",
        "ちょっと待って、今考えてる",
        "嗯嗯",
        "ㅋㅋㅋ",
        "Um...",
        "Euh…",
        "Déjame pensar.",
        "No need to respond.",
    ],
)
async def test_only_standalone_listening_cues_skip_reply_work(cue):
    model = PendingModel()
    service = ConversationAssist(AsyncMock(), model)
    try:
        service.observe(peer(1, cue))
        assert service._job is None and not model.requests
        model.ready.set()
        service.observe(peer(2, "えっと、次はどうする？"))
        await service._job
        assert model.requests[0][0] == [("peer", "えっと、次はどうする？")]
    finally:
        await service.close()


def test_translated_topic_recalls_self_without_another_speakers_story():
    memory = ReplyMemory()
    memory.remember(uuid4(), "me", "I am learning photography")
    memory.remember(uuid4(), "peer2", "My photography exhibition")
    for i in range(15):
        memory.remember(uuid4(), "peer1", f"separate topic {i}")
    context = memory.context(uuid4(), "peer1", "写真の話、覚えてる？", "Remember photography?")
    assert context[0] == ("earlier me", "I am learning photography")
    assert "exhibition" not in str(context)
    assert "photography" not in str(
        memory.context(uuid4(), "peer1", "次のゲームは？", "What game is next?")
    )


def test_mixed_group_register_stays_with_speaker_until_they_switch():
    turns = [("peer1", "お願いします")] + [("peer2", "そうだね")] * 6
    assert reply_style(turns + [("peer1", "また今度")], "auto") == "polite"
    assert reply_style(turns + [("peer1", "そうだね"), ("peer1", "また今度")], "auto") == "auto"


@pytest.mark.parametrize(
    "text",
    [
        "最高、また落ちた",
        "Great, it crashed again",
        "真棒，又掉线了",
        "좋네 또 튕겼어 ㅋㅋ",
        "Genial, se cayó otra vez",
        "Super, ça a encore planté",
    ],
)
def test_irony_requires_a_setback(text):
    assert mood(text) == "frustration"
    assert mood("このゲーム最高だね！") != "frustration"


async def test_teasing_gives_way_to_boundaries_and_surprise_is_not_consent():
    model = LocalReplyModel(AssistPreferences(style="playful"))
    rows = await model.generate([("peer", "からかわないでよ。")], "ja", "en")
    assert rows and all("?" not in r.meaning for r in rows)
    rows = await model.generate([("peer", "二人でデートしない？")], "ja", "en")
    assert any("友達" in row.text for row in rows)
    for source in ("アップデートしない？", "彼とデートしない？", "昨日デートしたよ"):
        assert not await model.generate([("peer", source)], "ja", "en")


async def test_interest_is_only_supplied_when_relevant_and_never_overrides_recent_choice():
    model = LocalReplyModel(AssistPreferences(interests="guitar"))
    bodies = []

    async def lines(system, body, limit, **kwargs):
        bodies.append(body)
        yield "どうしようかな|Let me think."

    model._lines = lines
    question = ("peer", "どこに行こうか？")
    rows = await model.generate([("me", "I want to take photos."), question], "ja", "en")
    assert "写真" in rows[0].text and "my_interests" not in bodies[-1]
    for turns in [
        [("me", "I don't want to take photos."), question],
        [("peer2", "I want to take photos."), question],
    ]:
        assert all("写真" not in r.text for r in await model.generate(turns, "ja", "en"))
    await model.generate([("peer", "趣味は何ですか？")], "ja", "en")
    assert bodies[-1]["my_interests"] == "guitar"
    assert not distinct(
        ReplyOption("どこがいい？", "", "Where do you want to go?"), (), question[1]
    )


async def test_concrete_suggestion_beats_filler_and_filler_remains_a_fallback():
    model = StreamingModel()

    async def stream(turns, reply, meaning):
        yield ReplyOption("なるほど", "", "I see.")
        if len(turns) == 1:
            yield ReplyOption("山の方が涼しそうだね", "", "The mountains sound cooler.")

    model.stream = stream
    service = ConversationAssist(AsyncMock(), model)
    try:
        for i, expected in enumerate(["山", "なるほど"]):
            event = peer(i + 1, "今日は暑いね")
            service.observe(event)
            await service._job
            assert [
                row.text.startswith(expected) for row in service.options_for(event.utterance_id)
            ] == [True]
    finally:
        await service.close()


async def test_frustration_rejects_blame_and_near_identical_reactions():
    model = LocalReplyModel()

    async def lines(system, body, limit, **kwargs):
        yield "運が悪いね|You're unlucky."
        yield "やったね|Good work."
        yield "大変だね|Rough stuff."

    model._lines = lines
    rows = await model.generate([("peer", "最高、また落ちたよ")], "ja", "en")
    assert [r.text for r in rows] == ["それはきついね"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("週末に一緒に遊ばない？", ("何時", "予定", "やめとく")),
        ("もう寝るね、おやすみ", ("おやすみ", "夢", "また")),
        ("その声ちょっとドキドキする", ("照れ", "ありがとう", "褒め")),
        ("初めてで緊張しています", ("緊張", "ゆっくり")),
    ],
)
async def test_distinct_direct_replies_need_no_inference(source, expected):
    model = LocalReplyModel()
    model._lines = Mock(side_effect=AssertionError("unexpected generation"))
    rows = await model.generate([("peer", source)], "ja", "en")
    assert len(rows) == len(expected)
    assert all(cue in row.text and row.meaning for cue, row in zip(expected, rows, strict=True))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            ReplyOption("ありがとう、うれしい！", "", "Thanks, that makes me happy."),
            ReplyOption("ありがとう、嬉しいよ", "ありがとう、うれしいよ", "Thanks, I'm happy."),
        ),
        (
            ReplyOption("うん、おやすみ！", "", "Good night."),
            ReplyOption("おやすみー", "", "Sleep tight."),
        ),
        (ReplyOption("没事，慢慢来", "", "Take it easy."), ReplyOption("没事", "", "It's fine.")),
        (
            ReplyOption("Pas de souci", "", "No worries."),
            ReplyOption("C’est rien", "", "No big deal."),
        ),
        (
            ReplyOption("どうしますか", "", "What shall we do"),
            ReplyOption("行きますか", "", "Shall we go"),
        ),
    ],
)
def test_spoken_duplicates_and_second_questions_are_suppressed(first, second):
    assert not distinct(second, (first,), "雑談")


async def test_generated_alternatives_are_independent_and_use_one_request():
    model = LocalReplyModel()
    calls = []

    async def lines(system, body, limit, **kwargs):
        calls.append(body)
        yield "どういたしまして|You're welcome."
        yield "他にどうですか？|Anything else?"
        yield "気づいてくれたんだ！|You noticed!"

    model._lines = lines
    rows = await model.generate([("peer", "その服似合ってるね")], "ja", "en")
    assert len(calls) == 1
    assert calls[0]["already_suggested"] == [r.text for r in rows[:2]]
    assert rows[-1].text == "気づいてくれたんだ！"


async def test_disbelief_and_reversed_hobby_questions_do_not_fill_slots():
    model = LocalReplyModel(AssistPreferences(interests="guitar"))

    async def lines(system, body, limit, **kwargs):
        if "my_interests" in body:
            yield "ギターを弾きます|I play guitar."
            yield "ギターは楽しいですか|Is guitar fun"
            yield "そちらは？|How about you?"
        else:
            yield "え、本当に受かったの？|Did you really pass?"

    model._lines = lines
    rows = await model.generate([("peer", "趣味は何ですか？")], "ja", "en")
    assert [r.text for r in rows] == ["ギターを弾きます", "そちらは？"]
    rows = await model.generate([("peer", "試験に受かったよ！")], "ja", "en")
    assert len(rows) == 2 and all("?" not in r.meaning for r in rows)


async def test_preference_question_does_not_choose_a_favorite_without_context():
    model = LocalReplyModel()
    rows = await model.generate([("peer", "犬と猫、どっちが好き？")], "ja", "en")
    assert len(rows) == 2
    assert all("犬" not in row.text and "猫" not in row.text for row in rows)


async def test_alternatives_for_a_statement_add_something_new():
    model = LocalReplyModel()
    rows = await model.generate([("peer", "泳ぐのが好きなんだ")], "ja", "en")
    assert len(rows) == 2 and "どんなところ" in rows[0].text
    assert not distinct(
        ReplyOption("友達と喧嘩したんだね", "", "You fought with your friend."),
        rows,
        "友達とけんかしちゃった",
    )
    assert distinct(
        ReplyOption("そんなこともできるんだね", "", "That's another skill!"),
        rows,
        "友達とけんかしちゃった",
    )


@pytest.mark.parametrize(
    ("before", "reaction"),
    [
        ("ゲームが落ちた", "最高だね。"),
        ("It crashed", "Just great."),
        ("또 튕겼어", "완전 좋네 ㅋㅋ"),
        ("又掉线了", "真棒啊"),
        ("Se cayó otra vez", "¡Genial!"),
        ("Ça a encore planté", "Super…"),
    ],
)
def test_irony_requires_adjacent_same_speaker_evidence(before, reaction):
    assert conversation_mood([("peer1", before), ("peer1", reaction)]) == "frustration"
    for first, last in [("peer1", "peer2"), ("peer", "peer"), ("me", "peer1")]:
        assert conversation_mood([(first, before), (last, reaction)]) != "frustration"


def test_positive_ambiguous_and_sensitive_reactions():
    now = ("peer1", "最高だね！")
    assert conversation_mood([("peer1", "試験受かったよ"), now]) == "milestone"
    assert conversation_mood([("peer1", "クラッシュしたけど直った"), now]) != "frustration"
    assert conversation_mood([("peer1", "また落ちた"), ("peer2", "水族館だよ"), now]) == "ambiguous"
    assert (
        conversation_mood([("peer1", "今日は落ち込んでる"), ("peer1", "まあいいけどね笑")])
        == "support"
    )
    assert (
        conversation_mood([("peer1", "今日は落ち込んでる"), ("peer1", "からかわないで")])
        == "boundary"
    )
    assert conversation_mood([("peer1", "アップデートみたい")]) == "neutral"


def test_other_speaker_is_excluded_unless_the_topic_links_them():
    history = [
        ("me", "I like making games."),
        ("peer1", "I build worlds."),
        ("peer2", "I prefer horror."),
    ]
    assert focused_dialogue(history + [("peer1", "Where should we go?")])[:-1] == history[:2]
    assert focused_dialogue(history + [("peer1", "What kind of horror?")])[:-1] == history
    assert focused_dialogue(history + [("peer1", "Fantastic!")]) == [("peer1", "Fantastic!")]


async def test_requests_for_register_do_not_change_settings_or_bleed_to_others():
    model = LocalReplyModel()
    request = ("peer1", "敬語じゃなくていいよ")
    test = ("peer1", "日本語がお上手ですね")
    opts = await model.generate([request, ("peer2", "敬語でお願いします"), test], "ja", "en")
    assert "まだまだだけどね" in opts[0].text
    formal = await model.generate([request, ("peer1", "敬語でお願いします"), test], "ja", "en")
    assert "ございます" in formal[0].text
    assert model.preferences.style == "auto"
    assert reply_style([request, ("peer2", "明日")], "auto") == "auto"
    assert reply_style([("peer", "タメ口でいいよ"), ("peer", "明日")], "auto") == "auto"
    assert reply_style([request, test], "polite") == "polite"
    assert (
        reply_style([("peer1", "「敬語でお願いします」と言った"), ("peer1", "明日")], "auto")
        != "casual"
    )


async def test_comment_about_others_is_not_a_flirt_or_a_compliment_to_me():
    model = LocalReplyModel()

    async def lines(system, body, limit, **kwargs):
        assert "someone ELSE" in system
        yield "ありがとう！|Thank you!"
        yield "仲がいいね|They get along well."

    model._lines = lines
    rows = await model.generate(
        [("peer1", "あの二人さ"), ("peer1", "デートみたいだね")], "ja", "en"
    )
    assert rows and "仲よさそう" in rows[0].text
    assert not any("照れ" in r.text for r in rows)
    rows = await model.generate([("peer1", "あの人、日本語が上手だね")], "ja", "en")
    assert [r.text for r in rows] == ["仲がいいね"]
    assert conversation_mood([("peer1", "あの人、日本語が上手だね")]) == "observer"
    assert conversation_mood([("peer1", "あの二人さ"), ("peer2", "デートみたいだね")]) == "flirt"


async def test_correction_removes_wrong_speakers_cards_and_cancels_pending_generation():
    model = StreamingModel()
    assist = ConversationAssist(AsyncMock(), model)

    def identified(who):
        return SpeakerAssignment(
            SpeakerAttribution("identified", SpeakerKey("test", "room", who), "test", "room")
        )

    try:
        event = replace(peer(1, "遊びませんか？"), speaker_assignment=identified("one"))
        assist.observe(event)
        await asyncio.wait_for(model.started.wait(), 2)
        assert assist.options_for(event.utterance_id)
        old = assist._job
        correction = replace(
            event,
            speaker_assignment=identified("two"),
            peer_lineage_revision=PeerCaptionRevision(
                lineage=PeerCaptionLineage(object()), attribution_only=True
            ),
        )
        assist.observe(correction)
        await asyncio.gather(old, return_exceptions=True)
        assert not assist.options_for(event.utterance_id)
        assert not assist.examples() and len(model.requests) == 1
    finally:
        await assist.close()


def test_authorship_and_future_commitments_arent_invented():
    assert not _parse("自分で作ったんだ|Made it myself.\nまた連絡するね|I'll message you.", "ja")


async def test_short_hesitation_after_space_does_not_cross_speakers_or_stall_new_questions():
    model = LocalReplyModel()
    model._lines = Mock(side_effect=AssertionError("unexpected inference"))
    previous = [("peer1", "今日は一人でいたい"), ("peer2", "いいよ")]
    assert not await model.generate(previous + [("peer1", "ちょっとね…")], "ja", "en")
    assert conversation_mood(previous + [("peer2", "ちょっとね…")]) != "listening"
    assert conversation_mood(previous + [("peer1", "今から遊ばない？")]) == "invitation"
    assert (
        conversation_mood(
            [("peer", "今日は一人でいたい"), ("peer2", "いいよ"), ("peer", "ちょっとね…")]
        )
        != "listening"
    )


async def test_third_party_credit_is_preserved_and_romanization_is_not_a_gloss():
    model = LocalReplyModel()
    rows = await model.generate(
        [("me", "My friend designed this."), ("peer", "すごいね！")], "ja", "en"
    )
    assert rows and all("myself" not in row.meaning for row in rows)
    assert not _parse("そうなの？|Sou na no? / Really?", "ja")


async def test_mild_affection_is_not_a_commitment():
    model = LocalReplyModel()
    history = [("peer1", "一緒にいると落ち着く"), ("peer1", "なんか照れるね")]
    rows = await model.generate(history, "ja", "en")
    assert len(rows) == 2 and "嬉しい" in rows[0].text
    assert all("好き" not in row.text for row in rows)
    assert conversation_mood([history[0], ("peer2", history[1][1])]) != "warm"
    assert conversation_mood([history[0], ("peer1", "もうやめてください")]) == "boundary"


@pytest.mark.parametrize(
    "source,allowed,blocked",
    [
        ("日本語の発音、あまり上手じゃない", "そうかな", "ありがとう"),
        ("『日本語上手だね』って昨日言われたんだ！", "嬉しいね", "ありがとう"),
        ("うちの弟、日本語が上手だよ", "嬉しいね", "ありがとう"),
        ("あの子は今一人でいたいんだって", "そっと", "またね"),
        ("一人でいたいわけじゃないよ。一緒にいてくれる？", "一緒", "またね"),
        ("もうその話はいいよ。", "わかった", "？"),
        ("今、声聞こえてる？", "マイクテスト", "聞こえてるよ"),
        ("このワールド、初めて来たの？", "おすすめ", "初めてだ"),
        ("お名前は何て呼べばいいですか？", "表示名", "データ"),
        ("さっきの話、覚えてる？", "ヒント", "覚えてるよ"),
        ("日本語、上手じゃん", "ありがとう", "そうかな"),
        ("ほんとに辛いスープですね", "辛いもの", "ありがとう"),
    ],
)
async def test_contrasting_speech_acts(source, allowed, blocked):
    model = LocalReplyModel()
    rows = await model.generate([("peer", source)], "ja", "en")
    assert rows and allowed in rows[0].text
    assert all(blocked not in r.text for r in rows)


@pytest.mark.parametrize(
    "language,source",
    [
        ("ja", "ミカ、日本語めっちゃ上手だね！"),
        ("ja", "ミカちゃん、あとで二人で遊ばない？"),
        ("zh", "小明，你要一起拍照吗？"),
        ("ko", "민수야 같이 사진 찍을래?"),
    ],
)
async def test_named_addressee_is_not_me_by_default(language, source):
    model = LocalReplyModel()
    model._lines = Mock(side_effect=AssertionError("must not call worker"))
    assert not await model.generate([("peer", source)], language, "en")


@pytest.mark.parametrize(
    "language,source,expected",
    [
        ("zh", "我不是想一个人待着，能陪陪我吗？", "陪"),
        ("ko", "혼자 있고 싶은 건 아니야. 같이 있어 줄래?", "같이"),
        ("zh", "我今天不想聊这个了。", "换"),
        ("ko", "그 얘기는 이제 그만하고 싶어.", "다른"),
        ("zh", "他夸我日语说得好。", "夸"),
        ("ko", "친구가 저보고 일본어 잘한다고 했어요.", "칭찬"),
        ("zh", "我该怎么称呼你？", "昵称"),
        ("ko", "뭐라고 부르면 될까요?", "닉네임"),
        ("zh", "你第一次来这个世界吗？", "好玩"),
        ("ko", "이 월드 처음 와 보세요?", "어디"),
    ],
)
async def test_other_languages_keep_viewpoint_and_readings(language, source, expected):
    rows = await LocalReplyModel().generate([("peer", source)], language, "en")
    assert rows and expected in rows[0].text
    assert all(r.pronunciation and r.meaning and "data" not in r.meaning.lower() for r in rows)


@pytest.mark.parametrize(
    "prior",
    [
        "I'm not available tonight.",
        "I'm working tonight.",
        "I won't be on tonight.",
        "I have plans tonight.",
        "Tonight won't work for me.",
        "今夜は忙しい",
    ],
)
async def test_schedule_carries_through_irrelevant_detail_but_not_correction(prior):
    question = ("peer", "今夜一緒に遊ばない？")
    model = LocalReplyModel()
    before = [("me", prior), ("me", "I love this world.")]
    rows = await model.generate(before + [question], "ja", "en")
    assert "無理" in rows[0].text and not any("何時" in r.text for r in rows)
    updated = await model.generate(
        before + [("me", "Actually I'm free tonight."), question], "ja", "en"
    )
    assert "何時" in updated[0].text


@pytest.mark.parametrize(
    "language,question", [("zh", "今晚一起玩吗？"), ("ko", "오늘 밤에 같이 놀래?")]
)
async def test_do_not_accept_conflicting_invitations(language, question):
    rows = await LocalReplyModel().generate(
        [("me", "I can't make it tonight."), ("peer", question)], language, "en"
    )
    assert rows and "tonight" in rows[0].meaning.lower()
    assert not any("what time" in r.meaning.lower() for r in rows)


def test_grounded_reaction_across_interruption():
    for words, expected in [
        ("またゲームが落ちたよ", "frustration"),
        ("試験に受かったよ", "milestone"),
    ]:
        before = ("peer1", words)
        after = ("peer1", "最高だね。")
        turns = [before, ("peer2", "マイク直すね"), after]
        assert conversation_mood(turns) == expected
        assert focused_dialogue(turns) == [before, after]
        assert conversation_mood([before, ("peer2", "新しい靴を買った"), after]) == "ambiguous"
    assert conversation_mood([("peer", "ゲームが落ちた"), ("peer", "最高だね")]) == "setback"
    assert (
        conversation_mood([("peer", "ゲームが落ちたけど直った"), ("peer", "最高だね")]) != "setback"
    )


@pytest.mark.parametrize(
    "source,reading",
    [
        ("スープが辛いよ", "からい"),
        ("今日は辛い一日だった", "つらい"),
        ("仕事が辛い", "つらい"),
        ("辛いものは苦手", "からい"),
        ("カレーが辛かった", "からかった"),
        ("何時ごろ？", "なんじごろ"),
        ("VRChatで会おう", "ぶいあーるちゃっと"),
        ("BGMが好き", "びーじーえむ"),
    ],
)
def test_contextual_guide_for_spoken_suggestions(source, reading):
    assert reading in _parse(source + "|Example", "ja")[0].pronunciation


async def test_interests_and_level_without_an_extra_call():
    m = LocalReplyModel(AssistPreferences(interests="metal", level="beginner"))
    m._lines = Mock(side_effect=AssertionError("unexpected generation"))
    assert (
        "メタル" in (await m.generate([("peer", "最近どんな音楽聴いてる？")], "ja", "en"))[0].text
    )
    assert "ありがとう！" == (await m.generate([("peer", "日本語上手だね")], "ja", "en"))[0].text
    assert (
        "ジャズ"
        in (
            await m.generate(
                [("me", "I love jazz."), ("peer", "最近どんな音楽聴いてる？")], "ja", "en"
            )
        )[0].text
    )


async def test_rejects_topic_drift_but_preserves_real_technical_discussion():
    m = LocalReplyModel()

    async def lines(*args, **kwargs):
        yield "データは残ってる？|Do you still have the data?"
        yield "落ち着こう|Let's take a breath."

    m._lines = lines
    rows = await m.generate([("peer", "サーバーが止まった")], "ja", "en")
    assert [r.text for r in rows] == ["落ち着こう"]
    rows = await m.generate([("peer", "データを消しちゃった")], "ja", "en")
    assert "データ" in rows[0].text


async def test_unlabelled_to_identified_cancels_stale_assist():
    model = StreamingModel()
    assist = ConversationAssist(AsyncMock(), model)
    try:
        current = peer(1, "行こうか")
        assist.observe(current)
        await asyncio.wait_for(model.started.wait(), 2)
        assert assist.options_for(current.utterance_id)
        old = assist._job
        assignment = SpeakerAssignment(
            SpeakerAttribution("identified", SpeakerKey("test", "room", "A"), "test", "room")
        )
        assist.observe(
            replace(
                current,
                speaker_assignment=assignment,
                peer_lineage_revision=PeerCaptionRevision(
                    lineage=PeerCaptionLineage(object()), attribution_only=True
                ),
            )
        )
        await asyncio.gather(old, return_exceptions=True)
        assert old.cancelled() and not assist.options_for(current.utterance_id)
        assert not assist.examples()
    finally:
        await assist.close()


async def test_optional_second_followup_waits_and_is_cancelled_by_speech(monkeypatch):
    monkeypatch.setattr("puripuly_heart.core.overlay.conversation_assist._QUIET_SECONDS", 0.08)
    model = StreamingModel()

    async def stream(*args):
        yield ReplyOption("おもしろいね", "", "That's interesting.")
        yield ReplyOption("おすすめある？", "おすすめある？", "Any recommendations?")

    model.stream = stream
    moments = []

    async def notify():
        moments.append(len(assist.options_for(assist._current)))

    assist = ConversationAssist(notify, model)
    try:
        assist.observe(peer(1, "アニメが好き"))
        await assist._job
        assert moments == [1, 2]
        assist.observe(spoken(2, "Yes"))
        assert not assist._options
    finally:
        await assist.close()


def test_card_layout_prefers_legibility_over_tiny_text():
    first = ReplyOption("短い", "みじかい", "Short")
    long = ReplyOption("长句", "pīn yīn " * 10, "Long")
    assert renderer._legible_replies((first, first, first), 1600, 140, 13) == (first,) * 3
    assert renderer._legible_replies((first, long, first), 640, 56, 5) == (first,)
    assert renderer._legible_replies((first, first, long), 640, 56, 5) == (first, first)


@pytest.mark.parametrize(
    "language,source,expected",
    [
        ("ja", "写真には写りたくないよ", "撮らない"),
        ("zh", "别拍我了", "不拍"),
        ("ko", "사진 찍기 싫어", "안 찍"),
        ("ja", "秘密にしてね", "内緒"),
        ("ko", "어디 사세요?", "비밀"),
        ("zh", "数据保存了吗", "确认"),
        ("ja", "データを保存したの？", "確認"),
        ("ko", "데이터 저장했어?", "확인"),
        ("ja", "また来週！", "またね"),
        ("ja", "今のもう一回お願い", "もう一回"),
    ],
)
async def test_consent_and_uncertainty(language, source, expected):
    m = LocalReplyModel()
    m._lines = Mock(side_effect=AssertionError("unnecessary model request"))
    rows = await m.generate([("peer", source)], language, "en")
    assert expected in rows[0].text


async def test_ownership_needs_matching_local_evidence():
    m = LocalReplyModel()
    for prior, expected in [
        ("I made my hat.", "私"),
        ("I made my avatar.", "部分"),
        ("She made my hat.", "部分"),
    ]:
        rows = await m.generate([("me", prior), ("peer", "この帽子、誰が作ったの？")], "ja", "en")
        assert expected in rows[0].text
    assert not await m.generate([("peer", "もう答えなくていいよ")], "ja", "en")


def test_short_greeting_can_be_reciprocated_without_allowing_other_echoes():
    assert distinct(
        ReplyOption("こんばんは！", "", "Good evening!"), (), "こんばんは", "Good evening!"
    )
    assert not distinct(ReplyOption("帰ろう", "", "Time to go."), (), "帰ろう", "Time to go.")
    assert (
        conversation_mood(
            [
                ("peer1", "ゲームがまた落ちた"),
                ("peer2", "ちょっと音量調整するね"),
                ("peer1", "いやあ最高だわ"),
            ]
        )
        == "frustration"
    )
    assert conversation_mood([("peer1", "游戏又崩溃了"), ("peer1", "太棒了")]) == "frustration"
    assert (
        conversation_mood([("peer1", "또 게임이 꺼졌네"), ("peer1", "아주 좋네")]) == "frustration"
    )


def test_presets_parse_in_every_supported_language():
    from puripuly_heart.core.overlay.reply_policy import _CARDS

    for variants in _CARDS.values():
        for lang, phrases in zip(("ja", "ja", "zh", "ko"), variants, strict=True):
            assert len(_parse(phrases, lang)) == len(phrases.splitlines()), phrases
    row = _parse('「れん」でいいよ|"Ren" is fine.', "ja")[0]
    assert row.text.startswith("「れん」") and row.meaning.startswith('"Ren"')


@pytest.mark.parametrize(
    "language,source",
    [("ja", "なんて呼べばいい？"), ("ko", "어떻게 불러 드리면 돼요?"), ("zh", "怎么称呼你？")],
)
async def test_names_use_explicit_current_self_alias_only(language, source):
    rows = await LocalReplyModel().generate(
        [
            ("me", "Call me Kai."),
            ("peer", "Call me Sam."),
            ("me", "Call me Ren."),
            ("peer", source),
        ],
        language,
        "en",
    )
    assert len(rows) == 1 and "Ren" in rows[0].text and "Ren" in rows[0].meaning


@pytest.mark.parametrize("earlier", [None, "one"])
async def test_presenter_removes_stale_options_on_attribution_change(earlier):
    model = StreamingModel()
    presenter = OverlayPresenter(OverlayCalibration(), conversation_assist=True)
    presenter._assist = ConversationAssist(presenter._refresh_assist, model)
    lineage = presenter.open_peer_caption_lineage()

    def speaker(value):
        return SpeakerAssignment(
            SpeakerAttribution("identified", SpeakerKey("test", "room", value), "test", "room")
        )

    try:
        initial = replace(
            peer(1, "遊ぼうか"),
            speaker_assignment=speaker(earlier) if earlier else None,
            peer_lineage_revision=PeerCaptionRevision(lineage),
        )
        await presenter.emit(initial)
        await asyncio.wait_for(model.started.wait(), 2)
        assert presenter.snapshot().blocks[0].reply_options
        await presenter.emit(
            replace(
                initial,
                seq=2,
                event_id="correction",
                speaker_assignment=speaker("two"),
                peer_lineage_revision=PeerCaptionRevision(lineage, attribution_only=True),
            )
        )
        assert presenter.snapshot().blocks[0].primary_text == initial.text
        assert not presenter.snapshot().blocks[0].reply_options
        assert not presenter._assist.examples()
    finally:
        await presenter.close()


@pytest.mark.parametrize(
    "language,source",
    [
        ("ja", "このワールド、自分で作ったんだ"),
        ("zh", "这个世界是我做的"),
        ("ko", "이 월드는 제가 만들었어요"),
    ],
)
async def test_followup_serves_a_different_purpose(language, source):
    rows = await LocalReplyModel().generate([("peer", source)], language, "en")
    assert "impressive" in rows[0].meaning and "hardest part" in rows[-1].meaning


@pytest.mark.parametrize(
    "language,source",
    [("zh", "今天我不想跟任何人说话"), ("ko", "오늘은 아무하고도 얘기하고 싶지 않아")],
)
async def test_does_not_probe_around_a_boundary(language, source):
    rows = await LocalReplyModel().generate([("peer", source)], language, "en")
    assert rows and all("?" not in row.meaning for row in rows)


async def test_correcting_earlier_constraint_retires_dependent_reply():
    model = StreamingModel()
    service = ConversationAssist(AsyncMock(), model)
    try:
        earlier = spoken(1, "I am free tonight.")
        service.observe(earlier)
        service.observe(peer(2, "今夜は？"))
        await asyncio.wait_for(model.started.wait(), 2)
        assert service._options
        service.observe(replace(earlier, seq=3, text="I am not free tonight."))
        assert not service._options and not service.examples()
    finally:
        await service.close()


async def test_ambiguous_positive_reaction_does_not_assert_what_happened():
    model = LocalReplyModel()

    async def lines(*args, **kwargs):
        yield "どうしたの？|What happened?"
        yield "すごいね！|That's amazing!"

    model._lines = lines
    rows = await model.generate(
        [("peer1", "またゲームが落ちた"), ("peer2", "このケーキおいしい"), ("peer1", "最高だね")],
        "ja",
        "en",
    )
    assert len(rows) == 1 and rows[0].text in ("何かあった？", "どうしたの？")
    assert not distinct(
        ReplyOption("八時以降でいいよ", "", "After eight is okay."),
        (ReplyOption("八時以降ならどう？", "", "How about after eight?"),),
        "六時に来れる？",
    )
    assert "好呀" in (await model.generate([("peer", "那我说慢点吧")], "zh", "en"))[0].text


@pytest.mark.parametrize(
    "language,source",
    [("ja", "声小さくないかな"), ("zh", "声音太小了吗"), ("ko", "제 목소리 잘 들려요?")],
)
async def test_mic_check_gives_a_listener_side_alternative(language, source):
    rows = await LocalReplyModel().generate([("peer", source)], language, "en")
    assert len(rows) == 2 and "mic" in rows[0].meaning and "my volume" in rows[1].meaning
