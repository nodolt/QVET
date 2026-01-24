"""Windows / CMD terminal setup so Rich colors render correctly."""

from __future__ import annotations

import os
import sys


def enable_windows_vt() -> None:
    """Enable ANSI escape processing on classic Windows consoles."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        enable_vt = 0x0004
        for handle_id in (-11, -12):  # stdout, stderr
            handle = kernel32.GetStdHandle(handle_id)
            if handle in (0, -1):
                continue
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                continue
            kernel32.SetConsoleMode(handle, mode.value | enable_vt)
    except (AttributeError, OSError, ValueError):
        pass


def init_terminal() -> None:
    """Call once at CLI startup before Rich output."""
    if sys.platform != "win32":
        return
    try:
        import colorama

        colorama.just_fix_windows_console()
    except ImportError:
        enable_windows_vt()


def stdout_supports_color() -> bool:
    """True when Rich can emit colors to the current stdout."""
    if not sys.stdout.isatty():
        return False
    init_terminal()
    try:
        from rich.console import Console

        console = Console(file=sys.stdout)
        return bool(console.is_terminal and console.color_system is not None)
    except Exception:
        return False
