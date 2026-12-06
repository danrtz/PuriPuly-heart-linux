from __future__ import annotations

import sys

import flet as ft

if sys.platform.startswith("linux"):
    PuriListView = ft.ListView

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
    from puri_scroll import PuriListView, PuriScrollView

__all__ = ["PuriListView", "PuriScrollView"]
