"""QVET.AI CLI banner for screen recordings."""

from __future__ import annotations

import sys
from typing import TextIO

from qvet_demo.telemetry.console_ui import get_console


def print_banner(stream: TextIO | None = None, *, command: str | None = None) -> None:
    """Print startup banner (Rich panel when available)."""
    if stream is not None and stream is not sys.stdout:
        # Custom stream: plain ASCII only
        print(
            "\n  +==============================================================+\n"
            "  |   QVET.AI  -  Coordinated Traffic Signal Intelligence      |\n"
            "  +==============================================================+\n",
            file=stream,
        )
        if command:
            print(f"  Command: {command}\n", file=stream)
        return
    get_console().print_banner(command=command)
