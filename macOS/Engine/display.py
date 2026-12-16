import asyncio
import importlib
import json
import os
import sys
import tempfile
import traceback
from collections import deque
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "libs"), str(ROOT / "src")]

import flet as ft

from puripuly_heart.core.overlay.furigana import RubySegment
from puripuly_heart.ui.components.bottom_nav import BottomNavBar
from puripuly_heart.ui.components.history_caption import history_caption
from puripuly_heart.ui.fonts import assets_dir, register_ui_fonts
from puripuly_heart.ui.i18n import set_locale
from puripuly_heart.ui.overlay_peer_contract import (
    OverlayPeerConsumerContract,
    OverlayPeerToggleContract,
)
from puripuly_heart.ui.shell.contract import AppShellSlots
from puripuly_heart.ui.shell.renderer import compose_app_shell
from puripuly_heart.ui.theme import (
    COLOR_DISPLAY_SOURCE,
    COLOR_ON_BACKGROUND,
    COLOR_PRIMARY,
    COLOR_SECONDARY,
    COLOR_SURFACE,
    COLOR_TRANS_ON,
    COLOR_WINDOW_BACKGROUND,
    get_app_theme,
)
from puripuly_heart.ui.views.about import AboutView
from puripuly_heart.ui.views.dashboard import DashboardView

QA = os.environ.get("PURI_QA_DIR")


def send(kind, **fields):
    print(json.dumps(dict(kind=kind, **fields), ensure_ascii=False), flush=True)


def tag(lang):
    return "zh-CN" if lang == "zh" else lang


def engine_code(lang):
    return "zh" if lang == "zh-CN" else lang


class Desktop:
    def __init__(self, page):
        self.page = page
        self.tab = 0
        self.data = {}
        self.turns = deque(maxlen=200)
        self.replies = []
        self.tip = None
        self.rows = {}
        self.expanded = True
        self.assist_open = True
        self.dashboard = d = DashboardView()
        self.languages = None
        self.privacy = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color=COLOR_TRANS_ON)
        self.status = ft.Text("", size=14, color=COLOR_DISPLAY_SOURCE, expand=True, max_lines=2)
        self.theme = ft.IconButton(
            ft.Icons.DARK_MODE_OUTLINED,
            icon_color=COLOR_SECONDARY,
            tooltip="Switch appearance",
            on_click=lambda _: send("theme"),
        )
        self.lock = ft.IconButton(
            ft.Icons.LOCK_OPEN,
            icon_color=COLOR_SECONDARY,
            tooltip="Lock or unlock floating captions",
            on_click=lambda _: send("lock"),
            visible=False,
        )
        self.dismiss = ft.IconButton(
            ft.Icons.CLOSE, icon_size=16, visible=False, on_click=lambda _: send("dismiss")
        )
        self.header = ft.Container(
            ft.Row(
                [
                    ft.Image(src="icons/icon.png", width=32, height=32),
                    ft.Text(
                        "PuriPuly <3", size=18, weight=ft.FontWeight.BOLD, color=COLOR_ON_BACKGROUND
                    ),
                    self.status,
                    self.dismiss,
                    self.privacy,
                    self.lock,
                    self.theme,
                ],
                spacing=12,
            ),
            padding=ft.Padding.symmetric(horizontal=18, vertical=6),
        )
        self.nav = BottomNavBar(self.select)
        for item, name in zip(
            self.nav._tab_containers, ("Dashboard", "Conversation", "Settings", "About")
        ):
            item.tooltip = name
        self.shell = compose_app_shell(AppShellSlots(self.header, d, self.nav, 16))
        self.body = self.shell.content_area
        self.outer = ft.Container(self.shell.root, expand=True, bgcolor=COLOR_WINDOW_BACKGROUND)
        self.screen = ft.Screenshot(self.outer, expand=True) if QA else self.outer
        self.about = None
        d.set_peer_auto_detect_available(False)
        d.set_self_secondary_source_language_codes([])
        slot = d.language_card._self_row._secondary_target_slot
        if slot:
            slot.set_enabled(False)
            slot.visible = False
        d.on_toggle_stt = lambda value: send("talk", flag=value)
        d.on_toggle_peer_translation = lambda value: send("listen", flag=value)
        d.on_toggle_translation = lambda value: send("trans", flag=value)
        d.on_toggle_overlay = lambda value: send("captions", flag=value)
        d.on_send_message = lambda _, s: send("type", source=s)
        d.on_language_change = self.language_change
        self.feed = ft.ListView(expand=True, spacing=12, auto_scroll=True)
        self.history = ft.Column(expand=True, spacing=12)
        self.suggestions = ft.Column(
            width=330,
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.chat = ft.Row(
            [
                ft.Container(
                    self.history, expand=True, bgcolor=COLOR_SURFACE, border_radius=16, padding=20
                ),
                ft.Container(self.suggestions, bgcolor=COLOR_SURFACE, border_radius=16, padding=16),
            ],
            spacing=12,
            expand=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.chat.visible = False
        self.body.content = ft.Stack([d, self.chat], expand=True, fit=ft.StackFit.EXPAND)
        self.page.add(self.screen)

    def language_change(self, c):
        send(
            "languages",
            codes=list(
                map(
                    engine_code,
                    [
                        c.source_code,
                        c.target_code,
                        c.peer_source_code or c.source_code,
                        c.peer_target_code or c.target_code,
                    ],
                )
            ),
        )

    def select(self, index):
        if index == 2:
            self.nav.select(self.tab)
            send("settings")
            return
        self.tab = index
        self.nav.select(index)
        if index == 3 and self.about is None:
            self.about = AboutView()
            self.body.content.controls.append(self.about)
        if index == 1:
            self.render_chat()
        self.dashboard.visible = index == 0
        self.chat.visible = index == 1
        if self.about is not None:
            self.about.visible = index == 3
        self.page.update()

    def turn(self, e):
        size = self.data.get("font", 21)

        def text(key, code, spans, color):
            ruby = (
                tuple(RubySegment(**v) for v in e.get(spans, []) if v)
                if self.data.get("readings")
                else ()
            )
            return history_caption(e[key], tag(e[code]), size, color, ruby)

        title = "You" if e["channel"] == "self" else "Conversation"
        pair = e["sourceLang"].upper() + " → " + e["targetLang"].upper()
        lines = [
            ft.Text(title + "      " + pair, size=14, color=COLOR_DISPLAY_SOURCE),
            text("source", "sourceLang", "first", COLOR_ON_BACKGROUND),
        ]
        if e["sourceLang"] != e["targetLang"]:
            lines.append(text("target", "targetLang", "second", COLOR_TRANS_ON))
        return ft.Container(
            ft.Column(lines, spacing=6, tight=True),
            bgcolor=COLOR_WINDOW_BACKGROUND,
            padding=16,
            border_radius=14,
        )

    def render_chat(self):
        def collapse(_):
            self.expanded = not self.expanded
            self.render_chat()
            self.page.update()

        def toggle_assist(_):
            self.assist_open = not self.assist_open
            self.render_chat()
            self.page.update()

        def tip(row):
            return lambda _: send("explain", source=row["text"])

        self.history.controls = [
            ft.Row(
                [
                    ft.IconButton(
                        ft.Icons.EXPAND_MORE if self.expanded else ft.Icons.CHEVRON_RIGHT,
                        on_click=collapse,
                        tooltip="Toggle history",
                    ),
                    ft.Text(
                        "Conversation history" if self.expanded else "Latest caption",
                        size=21,
                        expand=True,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        on_click=lambda _: send("clear"),
                        tooltip="Clear history",
                    ),
                ]
            ),
            self.feed,
        ]
        visible = list(self.turns) if self.expanded else list(self.turns)[-1:]
        cache = {}
        for e in visible:
            key = (id(e), self.data.get("font"), self.data.get("readings"))
            cache[key] = self.rows.get(key) or self.turn(e)
        self.rows = cache
        self.feed.controls = list(cache.values()) or [
            ft.Text("Start TALK or LISTEN to see captions here.", size=16)
        ]
        cards = [
            ft.Row(
                [
                    ft.Icon(ft.Icons.FAVORITE, color=COLOR_PRIMARY, size=21),
                    ft.Text("Conversation Assist", size=18, expand=True, weight=ft.FontWeight.BOLD),
                    ft.IconButton(
                        ft.Icons.EXPAND_LESS if self.assist_open else ft.Icons.EXPAND_MORE,
                        on_click=toggle_assist,
                        tooltip="Toggle Assist panel",
                    ),
                ]
            )
        ]
        if self.assist_open:
            if not self.data.get("assist"):
                cards.extend(
                    [
                        ft.Text(
                            "See private reply suggestions with pronunciation and meaning.", size=16
                        ),
                        ft.OutlinedButton("Enable Assist", on_click=lambda _: send("enableAssist")),
                    ]
                )
            elif not self.data.get("trans"):
                cards.append(ft.Text("Turn on TRANS to see reply suggestions.", size=16))
            elif not self.replies:
                cards.append(
                    ft.Text(
                        "Suggestions appear after a translated line from the other person.", size=16
                    )
                )
            else:
                for row in self.replies:
                    content = [ft.Text(row["text"], size=19, weight=ft.FontWeight.BOLD)]
                    if row["pronunciation"]:
                        content.append(ft.Text(row["pronunciation"], size=15, color=COLOR_TRANS_ON))
                    content.extend(
                        [
                            ft.Text(row["meaning"], size=16),
                            ft.TextButton("Explain", on_click=tip(row)),
                        ]
                    )
                    if self.tip and self.tip.get("phrase") == row["text"]:
                        content.append(ft.Text(self.tip.get("message", ""), size=15))
                    cards.append(
                        ft.Container(
                            ft.Column(content, tight=True, spacing=5),
                            padding=14,
                            bgcolor=COLOR_WINDOW_BACKGROUND,
                            border_radius=14,
                        )
                    )
                if self.data.get("adaptive"):
                    label = ["Beginner", "Simpler", "Adaptive", "Intermediate", "Advanced"][
                        2 + self.data.get("step", 0)
                    ]
                    cards.append(
                        ft.Row(
                            [
                                ft.TextButton("Easier", on_click=lambda _: send("adjust", seq=-1)),
                                ft.Text(label, size=13),
                                ft.TextButton("Harder", on_click=lambda _: send("adjust", seq=1)),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        )
                    )
        self.suggestions.width = 330 if self.assist_open else 44
        self.suggestions.controls = (
            cards
            if self.assist_open
            else [
                ft.IconButton(
                    ft.Icons.CHEVRON_LEFT,
                    on_click=toggle_assist,
                    tooltip="Show Conversation Assist",
                ),
                ft.Icon(ft.Icons.FAVORITE, color=COLOR_PRIMARY, size=20),
            ]
        )

    def sync(self, state):
        old = self.data
        self.data = state
        d = self.dashboard
        self.privacy.value = "  ·  ".join(
            s
            for s, on in [
                ("Cloud", state.get("cloud")),
                ("VRChat sending enabled", state.get("osc")),
            ]
            if on
        )
        if not self.turns and old.get("ready") != state["ready"]:
            d.set_status("connected" if state["ready"] else "connecting", replace_content=True)
        self.page.theme_mode = ft.ThemeMode.DARK if state["dark"] else ft.ThemeMode.LIGHT
        self.theme.icon = (
            ft.Icons.LIGHT_MODE_OUTLINED if state["dark"] else ft.Icons.DARK_MODE_OUTLINED
        )
        self.lock.visible = state["captions"]
        self.lock.icon = ft.Icons.LOCK_OPEN if state["unlocked"] else ft.Icons.LOCK
        d.set_stt_enabled(state["talk"])
        d.set_translation_enabled(state["trans"])
        d.stt_button.disabled = d.peer_button.disabled = not state["ready"]

        def switch(value):
            return OverlayPeerToggleContract(value, value, True, "on" if value else "off")

        d.set_overlay_peer_contract(
            OverlayPeerConsumerContract(
                switch(state["captions"]), switch(state["listen"]), state["captions"]
            )
        )
        if state["codes"] != self.languages:
            self.languages = state["codes"]
            d.set_languages_from_codes(*map(tag, self.languages))
        self.status.value = state["issue"] or state["stage"] or state["route"] or state["mode"]
        self.dismiss.visible = bool(state["issue"])
        if not state["assist"]:
            self.replies = []
        if self.tab == 1 and any(
            old.get(k) != state.get(k)
            for k in ("readings", "step", "assist", "adaptive", "font", "trans")
        ):
            self.render_chat()

    async def receive(self, e):
        k = e["kind"]
        d = self.dashboard
        if k == "sync":
            initial = not self.data
            self.sync(e)
            if initial:
                self.page.update()
                with suppress(TimeoutError, RuntimeError):
                    async with asyncio.timeout(1):
                        await self.page.window.wait_until_ready_to_show()
                        await self.page.window.center()
                self.page.window.visible = True
        elif k == "caption":
            if len(self.turns) == self.turns.maxlen:
                self.rows = {k: v for k, v in self.rows.items() if k[0] != id(self.turns[0])}
            self.turns.append(e)
            d.set_display_text(e["source"], language_code=tag(e["sourceLang"]), animate=False)
            if e["sourceLang"] != e["targetLang"]:
                d.set_display_translation_text(e["target"], language_code=tag(e["targetLang"]))
        elif k == "original":
            d.set_display_text(e["source"])
        elif k == "replies":
            self.replies = e.get("rows", []) if self.data.get("assist") else []
        elif k in ("clear", "expired", "erase"):
            self.replies = []
            self.tip = None
            if k == "erase":
                self.turns.clear()
                self.rows.clear()
                self.feed.controls.clear()
                d.set_status("connected", replace_content=True)
        elif k == "explanation":
            if any(row["text"] == e.get("phrase") for row in self.replies):
                self.tip = e
        elif k == "reveal":
            self.page.window.visible = True
            self.page.window.minimized = False
            self.page.update()
            await self.page.window.to_front()
        elif k == "fold" and QA:
            self.expanded = False
            self.assist_open = False
            self.render_chat()
        elif k == "privateTest" and QA:
            d._on_submit("Good morning!")
            return
        elif k == "verifyControls" and QA:
            d._toggle_overlay()
            d._toggle_translation()
            d._on_peer_source_select("ko")
            return
        elif k == "travel":
            self.select(e["seq"])
        elif k == "capture" and QA:
            await asyncio.sleep(0.38)
            data = await self.screen.capture(pixel_ratio=2)
            (Path(QA) / (e["source"] + ".png")).write_bytes(data)
            send("saved", source=e["source"])
        if self.tab == 1 and k in (
            "caption",
            "replies",
            "clear",
            "erase",
            "explanation",
            "expired",
        ):
            self.render_chat()
        self.page.update()


async def app(page):
    set_locale("en")
    page.title = "PuriPuly Heart"
    page.padding = 0
    page.spacing = 0
    page.bgcolor = COLOR_WINDOW_BACKGROUND
    page.window.visible = False
    page.window.width = 1110
    page.window.height = 810
    page.window.min_width = 920
    page.window.min_height = 650
    page.theme = get_app_theme()
    page.dark_theme = get_app_theme(dark=True)
    register_ui_fonts(page)
    desk = Desktop(page)

    def reset_motion():
        desk.nav.will_unmount()
        desk.dashboard.will_unmount()
        if desk.about is not None:
            desk.about.will_unmount()

    async def disconnect(e):
        reset_motion()

    page.on_disconnect = disconnect

    async def window_event(e):
        if e.type == ft.WindowEventType.CLOSE:
            send("quit")

    page.window.on_event = window_event

    async def keyboard(e):
        if e.meta and e.key == ",":
            send("settings")
        if e.key == "Tab" and desk.tab == 0:
            desk.dashboard.handle_message_input_tab_key()

    page.on_keyboard_event = keyboard
    reader = asyncio.StreamReader(limit=2**22)
    await asyncio.get_running_loop().connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer
    )
    send("mounted", codes=[engine_code(code) for code, _ in desk.dashboard._LANG_OPTIONS])

    async def read():
        while line := await reader.readline():
            try:
                e = json.loads(line)
                if e["kind"] == "quit":
                    break
                await desk.receive(e)
            except Exception:
                traceback.print_exc()
                send("uiError")
        reset_motion()
        with suppress(RuntimeError, asyncio.CancelledError):
            await page.window.close()

    page.run_task(read)


async def run():
    os.umask(0o077)
    client = Path(
        os.environ.get(
            "PURI_CLIENT", ROOT.parents[1] / "Helpers/PuriPuly Heart.app/Contents/MacOS/Flet"
        )
    )
    with tempfile.TemporaryDirectory(prefix="puri-", dir="/tmp") as tmp:
        os.environ["FLET_SERVER_UDS_PATH"] = tmp + "/socket"
        os.environ["FLET_HIDE_WINDOW_ON_START"] = "true"
        server = await importlib.import_module("flet.app").__run_socket_server(main=app)
        try:
            proc = await asyncio.create_subprocess_exec(
                client,
                server.page_url,
                tmp + "/view.pid",
                str(assets_dir()),
                stdout=sys.stderr,
                stderr=sys.stderr,
            )
            send("window", seq=proc.pid)
            await proc.wait()
        finally:
            await server.close()


if __name__ == "__main__":
    asyncio.run(run())
