"""Structured console logging for QVET.AI demo layers."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import TextIO

from qvet_demo.telemetry.console_ui import QvetConsole, get_console, reset_console


@dataclass
class QvetLogger:
    """Tagged logger for demo observability (Rich UI or plain fallback)."""

    stream: TextIO = sys.stdout
    plain: bool = False

    def __post_init__(self) -> None:
        if self.plain or os.environ.get("QVET_PLAIN", "").strip() in ("1", "true", "yes"):
            os.environ.setdefault("QVET_PLAIN", "1")
        self._ui: QvetConsole = get_console(plain=self.plain)

    def _emit(self, layer: str, message: str) -> None:
        self._ui.emit(layer, message)

    def boot(self, message: str) -> None:
        self._emit("BOOT", message)

    def perception(self, message: str) -> None:
        self._emit("PERCEPTION", message)

    def tracking(self, message: str) -> None:
        self._emit("TRACKING", message)

    def state(self, message: str) -> None:
        self._emit("STATE", message)

    def decision(self, message: str) -> None:
        self._emit("DECISION", message)

    def simulation(self, message: str) -> None:
        self._emit("SIMULATION", message)

    def metric(self, message: str) -> None:
        self._emit("METRIC", message)

    def artifact(self, message: str) -> None:
        self._emit("ARTIFACT", message)

    def pilot(self, message: str) -> None:
        self._emit("PILOT", message)

    def section(self, title: str) -> None:
        self._ui.rule(title)

    def state_block(self, title: str, rows: list[tuple[str, str]]) -> None:
        self._ui.print_kv_block(title, rows)

    def print_run_summary(
        self,
        *,
        mode: str,
        input_desc: str,
        artifacts: list[str],
        key_results: list[str],
        pilot_notes: list[str],
    ) -> None:
        self._ui.print_run_summary(
            mode=mode,
            input_desc=input_desc,
            artifacts=artifacts,
            key_results=key_results,
            pilot_notes=pilot_notes,
        )


_log: QvetLogger | None = None


def get_logger(*, plain: bool | None = None, force_new: bool = False) -> QvetLogger:
    global _log
    if force_new:
        reset_console()
        _log = None
    if _log is None:
        _log = QvetLogger(plain=bool(plain) if plain is not None else False)
    return _log
