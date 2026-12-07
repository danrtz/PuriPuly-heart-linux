from __future__ import annotations

import asyncio
import socket

from puripuly_heart.ui.desktop_window_zorder import (
    NoopWindowZOrderPort,
    WindowBoundsConfirmation,
    WindowVisibilityConfirmation,
    WindowZOrderResult,
)

type Bounds = tuple[int, int, int, int]


class WaylandCaptionLayer(NoopWindowZOrderPort):
    def __init__(self) -> None:
        self._control, self._viewer = socket.socketpair(type=socket.SOCK_DGRAM)
        self._control.setblocking(False)
        self._query_lock = asyncio.Lock()
        self.bounds: Bounds | None = None

    @property
    def viewer_fd(self) -> int:
        return self._viewer.fileno()

    def bind_process(self, pid: int) -> None:
        self._viewer.close()

    def close(self) -> None:
        self._viewer.close()
        self._control.close()

    def set_bounds(self, x: int, y: int, width: int, height: int) -> None:
        self._control.send(f"B {x} {y} {width} {height}".encode("ascii"))
        self.bounds = (x, y, width, height)

    def set_click_through(self, enabled: bool) -> None:
        self._control.send(b"L1" if enabled else b"L0")

    async def _query(self) -> tuple[bool, bool, Bounds]:
        async with self._query_lock:
            self._control.send(b"?")
            loop = asyncio.get_running_loop()
            result = await asyncio.wait_for(loop.sock_recv(self._control, 128), 0.25)
        mapped, locked, x, y, width, height = map(int, result.split())
        return bool(mapped), bool(locked), (x, y, width, height)

    async def reassert_topmost_after_click_through(self) -> WindowZOrderResult:
        self.set_click_through(True)
        mapped, locked, _ = await self._query()
        return WindowZOrderResult(
            applied=mapped and locked,
            reason="wayland_layer",
            click_through_confirmed=locked,
            topmost_style_present=mapped,
        )

    async def _observe(
        self, target: Bounds, *, require_visible: bool
    ) -> tuple[bool, Bounds | None]:
        deadline = asyncio.get_running_loop().time() + 2.0
        mapped, observed = False, None
        while asyncio.get_running_loop().time() < deadline:
            try:
                mapped, _, observed = await self._query()
            except TimeoutError:
                continue
            if observed == target and (mapped or not require_visible):
                break
            await asyncio.sleep(0.025)
        return mapped, observed

    async def confirm_window_bounds(
        self, expected_title: str, *, x: int, y: int, width: int, height: int
    ) -> WindowBoundsConfirmation:
        target = x, y, width, height
        self.set_bounds(*target)
        _, observed = await self._observe(target, require_visible=False)
        return WindowBoundsConfirmation(
            confirmed=observed == target,
            bounds_confirmed=observed == target,
            title_confirmed=observed is not None,
            reason="wayland_layer",
            observed_bounds=observed,
        )

    async def confirm_window_visible(
        self, expected_title: str, *, x: int, y: int, width: int, height: int, on_first_visible=None
    ) -> WindowVisibilityConfirmation:
        target = x, y, width, height
        self._control.send(b"S")
        mapped, observed = await self._observe(target, require_visible=True)
        if mapped and on_first_visible is not None:
            on_first_visible()
        return WindowVisibilityConfirmation(
            confirmed=mapped and observed == target,
            visible_confirmed=mapped,
            bounds_confirmed=observed == target,
            title_confirmed=observed is not None,
            reason="wayland_layer",
            observed_bounds=observed,
        )
