from __future__ import annotations

import asyncio
import signal
from collections.abc import Iterator
from contextlib import contextmanager, suppress


class TranslationPriority:
    def __init__(self) -> None:
        self._workers: set[asyncio.subprocess.Process] = set()
        self._active = 0

    def register(self, worker: asyncio.subprocess.Process) -> None:
        self._workers.add(worker)
        if self._active:
            self._pause(worker)

    def unregister(self, worker: asyncio.subprocess.Process) -> None:
        self._workers.discard(worker)
        if self._active:
            self._resume(worker)

    @staticmethod
    def _pause(worker: asyncio.subprocess.Process) -> None:
        with suppress(OSError):
            worker.send_signal(signal.SIGSTOP)

    @staticmethod
    def _resume(worker: asyncio.subprocess.Process) -> None:
        with suppress(OSError):
            worker.send_signal(signal.SIGCONT)

    @contextmanager
    def foreground(self) -> Iterator[None]:
        self._active += 1
        try:
            if self._active == 1:
                for worker in tuple(self._workers):
                    self._pause(worker)
            yield
        finally:
            self._active -= 1
            if not self._active:
                for worker in tuple(self._workers):
                    self._resume(worker)


translation_priority = TranslationPriority()
