"""Independent 500 ms controller authority watchdog."""

from __future__ import annotations

from qvet_demo.integration.controller.base import ControllerBackend


class ControlWatchdog:
    def __init__(self, backend: ControllerBackend, *, timeout_ms: int = 500) -> None:
        if timeout_ms <= 0:
            raise ValueError("timeout_ms must be positive")
        self._backend = backend
        self._timeout_ns = timeout_ms * 1_000_000
        self._last_heartbeat_ns: int | None = None
        self._released = False

    def heartbeat(self, ts_monotonic_ns: int) -> None:
        if ts_monotonic_ns < 0:
            raise ValueError("heartbeat timestamp must be non-negative")
        self._last_heartbeat_ns = ts_monotonic_ns
        self._released = False

    def tick(self, now_monotonic_ns: int) -> bool:
        if self._released or self._last_heartbeat_ns is None:
            return False
        elapsed = now_monotonic_ns - self._last_heartbeat_ns
        if elapsed < self._timeout_ns:
            return False
        self._backend.release_control()
        self._released = True
        return True
