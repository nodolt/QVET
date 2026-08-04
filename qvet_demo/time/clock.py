"""Monotonic, UTC, and PTP-aware clocks with explicit uncertainty."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic_ns, time_ns
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ClockReading:
    monotonic_ns: int
    utc_ns: int
    uncertainty_us: int
    synchronized: bool

    def __post_init__(self) -> None:
        if min(self.monotonic_ns, self.utc_ns, self.uncertainty_us) < 0:
            raise ValueError("clock readings must be non-negative")


class Clock(Protocol):
    def now(self) -> ClockReading: ...


class SystemClock:
    def now(self) -> ClockReading:
        return ClockReading(monotonic_ns(), time_ns(), 1_000, False)


class PtpClock:
    def __init__(
        self,
        *,
        monotonic_source: Callable[[], int] = monotonic_ns,
        utc_source: Callable[[], int] = time_ns,
        offset_us: Callable[[], int],
        uncertainty_us: Callable[[], int],
        maximum_uncertainty_us: int = 5_000,
    ) -> None:
        self._monotonic_source = monotonic_source
        self._utc_source = utc_source
        self._offset_us = offset_us
        self._uncertainty_us = uncertainty_us
        self._maximum_uncertainty_us = maximum_uncertainty_us

    def now(self) -> ClockReading:
        uncertainty = self._uncertainty_us()
        if uncertainty < 0:
            raise ValueError("PTP uncertainty must be non-negative")
        return ClockReading(
            monotonic_ns=self._monotonic_source(),
            utc_ns=self._utc_source() + self._offset_us() * 1_000,
            uncertainty_us=uncertainty,
            synchronized=uncertainty <= self._maximum_uncertainty_us,
        )


class ManualClock:
    def __init__(self, reading: ClockReading) -> None:
        self._reading = reading

    def now(self) -> ClockReading:
        return self._reading

    def set(self, reading: ClockReading) -> None:
        self._reading = reading
