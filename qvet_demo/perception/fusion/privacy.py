"""Volatile pixel-buffer ownership with deterministic zeroization."""

from __future__ import annotations

from types import TracebackType
from typing import Self


class VolatilePixelBuffer:
    """Own a mutable frame only for the duration of an edge inference scope."""

    def __init__(self, data: bytearray) -> None:
        self._data = data
        self._closed = False

    def __enter__(self) -> Self:
        if self._closed:
            raise RuntimeError("pixel buffer has already been released")
        return self

    @property
    def view(self) -> memoryview:
        if self._closed:
            raise RuntimeError("pixel buffer has been released")
        return memoryview(self._data)

    def close(self) -> None:
        if self._closed:
            return
        self._data[:] = b"\x00" * len(self._data)
        self._closed = True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __bytes__(self) -> bytes:
        raise RuntimeError("raw pixel buffers cannot be serialized")
