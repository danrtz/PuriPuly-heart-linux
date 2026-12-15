from __future__ import annotations

import contextlib
import importlib
import subprocess
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from puripuly_heart.config.process_capture_resolution import (
    ProcessCaptureCandidate,
    ProcessCaptureResolver,
)
from puripuly_heart.config.settings_vnext.schema import AppSettingsVNext
from puripuly_heart.core.audio.process_identity import default_current_user_process_snapshots


class WindowsProcessCaptureInventoryAdapter:
    def candidates(self) -> tuple[ProcessCaptureCandidate, ...]:
        if sys.platform.startswith("linux"):
            from puripuly_heart.core.audio.linux_inventory import LinuxProcessCaptureResolver

            try:
                return LinuxProcessCaptureResolver().enumerate_candidates()
            except OSError, RuntimeError, subprocess.TimeoutExpired:
                return ()
        return ProcessCaptureResolver(
            snapshots=default_current_user_process_snapshots()
        ).enumerate_candidates()


class WindowsLoopbackDeviceInventoryAdapter:
    def names(self) -> tuple[str, ...]:
        if sys.platform.startswith("linux"):
            from puripuly_heart.core.audio.linux_inventory import audio_devices

            try:
                return tuple(device.label for device in audio_devices(outputs=True))
            except OSError, RuntimeError, subprocess.TimeoutExpired:
                return ()
        names: list[str] = []
        manager = None
        try:
            pyaudio = importlib.import_module("pyaudiowpatch")
            manager = pyaudio.PyAudio()
            seen: set[str] = set()
            for info in manager.get_loopback_device_info_generator():
                name = str(info.get("name", "") or "").strip()
                if not name or name in seen:
                    continue
                seen.add(name)
                names.append(name)
        except Exception:
            return tuple(names)
        finally:
            if manager is not None:
                with contextlib.suppress(Exception):
                    manager.terminate()
        return tuple(names)


@dataclass(frozen=True, slots=True)
class PeerCaptureTargetRuntimeEffectsAdapter:
    refresh_peer: Callable[[], Awaitable[bool]]
    sync_effective_flags: Callable[[object], None]
    refresh_presentation: Callable[[], None]

    async def apply_capture_target(self, settings: AppSettingsVNext) -> bool:
        applied = await self.refresh_peer()
        self.sync_effective_flags(settings)
        self.refresh_presentation()
        return applied


__all__ = [
    "PeerCaptureTargetRuntimeEffectsAdapter",
    "WindowsLoopbackDeviceInventoryAdapter",
    "WindowsProcessCaptureInventoryAdapter",
]
