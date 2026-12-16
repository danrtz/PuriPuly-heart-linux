from __future__ import annotations

import sys

import flet as ft

if sys.platform == "darwin" or sys.platform.startswith("linux"):
    PuriListView = ft.ListView
    PuriCaptionColumn = ft.Column

    class PuriCaptionSlot(ft.Column):
        def __init__(self, *, compact=False, **kwargs):
            super().__init__(**kwargs)
            self.compact = compact

    class PuriReadingText(ft.Text):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.reading_runs = []
            self.reading_size = 14
            self.reading_band = 18
            self.reserve_readings = False

    class PuriScrollView(ft.ListView):
        def __init__(self, *, content: ft.Control, follow_to_end: bool = False, **kwargs):
            super().__init__(
                controls=[content],
                auto_scroll=follow_to_end,
                build_controls_on_demand=False,
                **kwargs,
            )
            self.follow_to_end = follow_to_end

        @property
        def content(self) -> ft.Control:
            return self.controls[0]

        @content.setter
        def content(self, control: ft.Control) -> None:
            self.controls = [control]

else:
    from puri_scroll import (
        PuriCaptionColumn,
        PuriCaptionSlot,
        PuriListView,
        PuriReadingText,
        PuriScrollView,
    )

__all__ = [
    "PuriCaptionColumn",
    "PuriCaptionSlot",
    "PuriReadingText",
    "PuriListView",
    "PuriScrollView",
]
