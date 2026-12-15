from __future__ import annotations

import asyncio
import signal
from dataclasses import replace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import flet as ft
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
from puripuly_heart.core.overlay.conversation_assist import ConversationAssist, _parse
from puripuly_heart.core.overlay.presenter import OverlayPresenter
from puripuly_heart.core.overlay.protocol import OverlayPresentationSnapshot, ReplyOption
from puripuly_heart.core.overlay.sink import SelfActiveUpdate, SelfTranscriptFinal, TranslationFinal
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
