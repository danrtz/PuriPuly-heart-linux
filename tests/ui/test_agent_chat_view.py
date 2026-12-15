from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import flet as ft

from puripuly_heart.app.ports.agent_chat import (
    AgentChatSnapshot,
    AgentTurnResult,
)
from puripuly_heart.core.conversation_history import ConversationHistory
from puripuly_heart.ui.views import agent_chat
from puripuly_heart.ui.views.agent_chat import AgentChatHooks, AgentChatView


class Owner:
    def __init__(self, snapshot: AgentChatSnapshot) -> None:
        self.snapshot = snapshot
        self.calls: list[tuple] = []
        self.observers = []

    def observe(self, callback):
        self.observers.append(callback)
        return lambda: self.observers.remove(callback)

    def publish(self, snapshot: AgentChatSnapshot) -> None:
        self.snapshot = snapshot
        for callback in tuple(self.observers):
            callback(snapshot)

    async def confirm(self, card_id, approved):
        self.calls.append(("confirm", card_id, approved))
        self.publish(replace(self.snapshot, confirmation=None))
        if approved:
            return {"status": "applied", "changes": {"stt.provider": "gemini_transcribe"}}
        return {"status": "declined"}

    def activate_setup_action(self, action_id):
        self.calls.append(("activate", action_id))
        return {"status": "opened"}

    def mark_setup_action_displayed(self, action_id):
        self.calls.append(("setup_displayed", action_id))
        return {"status": "displayed"}

    def mark_secure_entry_displayed(self, request_id):
        self.calls.append(("secure_displayed", request_id))
        return {"status": "displayed"}

    def mark_report_displayed(self, offer_id):
        self.calls.append(("report_displayed", offer_id))
        return {"status": "displayed"}

    async def submit_secure_entry(self, request_id, value):
        self.calls.append(("submit", request_id))
        assert value == "synthetic-key"
        return {"status": "failed", "request_id": request_id}

    def cancel_secure_entry(self, request_id):
        self.calls.append(("cancel_secure", request_id))
        return {"status": "cancelled"}

    async def send_report(self, offer_id):
        self.calls.append(("send_report", offer_id))
        return {"status": "sending"}

    def reject_report(self, offer_id):
        self.calls.append(("reject_report", offer_id))
        return {"status": "rejected"}

    async def send(self, text, *, diagnostic_id=None):
        self.calls.append(
            ("send", text) if diagnostic_id is None else ("send", text, diagnostic_id)
        )
        return AgentTurnResult("completed", "")

    def new_conversation(self):
        self.calls.append(("new",))


def snapshot(**fields) -> AgentChatSnapshot:
    base = AgentChatSnapshot(enabled=True, busy=False, phase="idle", messages=(), tool_results=())
    return replace(base, **fields)


def texts(control):
    return [item.value for item in agent_chat._texts(control)]


def test_history_furigana_covers_both_languages_and_can_be_disabled():
    history = ConversationHistory()
    history.append_conversation_record(
        source="Peer",
        channel="peer",
        utterance_id="p",
        source_text="今日は東京で食べる。",
        translated_text="Eating in Tokyo.",
        source_language="ja",
        target_language="en",
    )
    history.append_conversation_record(
        source="You",
        channel="self",
        utterance_id="s",
        source_text="I study Japanese.",
        translated_text="日本語を勉強しています。",
        source_language="en",
        target_language="ja-JP",
    )
    enabled = True
    view = AgentChatView(
        Owner(snapshot()),
        AgentChatHooks(conversation_history=history, furigana_enabled=lambda: enabled),
    )
    view._open_history()
    rows = view._history_content.controls
    assert "きょう" in texts(rows[0])
    assert "にほん" in texts(rows[1])
    for row in rows:
        readings = [item for item in agent_chat._texts(row) if item.value in {"きょう", "にほん"}]
        assert readings and all(item.size >= 15 for item in readings)
    enabled = False
    assert view._show_history_window()
    assert view._history_content.controls[0] is rows[0]
    assert "今日は東京で食べる。" in texts(rows[0])
    assert "日本語を勉強しています。" in texts(rows[1])
    assert "きょう" not in texts(rows[0])


def test_history_can_widen_and_hide_chat_without_losing_bilingual_turns():
    history = ConversationHistory()
    source = "日本語の文章です。" * 30
    translation = ("This is the corresponding English translation. " * 25).strip()
    history.append_conversation_record(
        source="Listen",
        channel="peer",
        utterance_id="synthetic",
        source_text=source,
        translated_text=translation,
        source_language="ja",
        target_language="en",
        peer_caption_revision=1,
    )
    view = AgentChatView(Owner(snapshot()), AgentChatHooks(conversation_history=history))
    view._open_history()
    view.on_size_change(SimpleNamespace(width=1400))
    view._start_history_drag(SimpleNamespace(global_position=ft.Offset(490, 0)))
    view._drag_history_divider(SimpleNamespace(global_position=ft.Offset(730, 0)))
    assert view._left_panel.width == 731

    view._history_expand.on_click(None)
    assert not view._chat_panel.visible
    assert view._left_panel.expand and view._left_panel.width is None
    source_control, translated_control, _timestamp = agent_chat._texts(view._history_content)
    assert source_control.size == translated_control.size
    assert source_control.value == source
    assert translated_control.value == translation
    assert source_control.max_lines is translated_control.max_lines is None

    view._history_expand.on_click(None)
    assert view._chat_panel.visible
    assert view._left_panel.width == 731
