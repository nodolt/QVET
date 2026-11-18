"""Integer pricing for accepted incremental mapping coverage."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_autonomy.contracts._base import JsonValue

POLICY = "capture-value/1"
BPS = 10_000
REFRESH_WINDOW_NS = 24 * 60 * 60 * 1_000_000_000
MIN_REVISIT_NS = 5 * 60 * 1_000_000_000
MIN_GAIN_BPS = 1_000


class CaptureIneligible(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class CellValue:
    h3_cell: str
    observed_at_ns: int
    quality_bps: int
    previous_at_ns: int | None
    previous_quality_bps: int

    @property
    def gain_bps(self) -> int:
        if self.previous_at_ns is None:
            return self.quality_bps
        age = self.observed_at_ns - self.previous_at_ns
        if age < MIN_REVISIT_NS:
            return 0
        remaining = max(0, REFRESH_WINDOW_NS - age)
        prior = self.previous_quality_bps * remaining // REFRESH_WINDOW_NS
        return max(0, self.quality_bps - prior)

    def to_evidence(self) -> dict[str, JsonValue]:
        return {
            "h3_cell": self.h3_cell,
            "observed_at_ns": str(self.observed_at_ns),
            "quality_bps": self.quality_bps,
            "previous_at_ns": None
            if self.previous_at_ns is None
            else str(self.previous_at_ns),
            "previous_quality_bps": self.previous_quality_bps,
            "gain_bps": self.gain_bps,
            "reason": "NEW_COVERAGE"
            if self.previous_at_ns is None
            else "USEFUL_REVISIT",
        }


def price_atomic(
    bounty_atomic: int, target_count: int, cells: tuple[CellValue, ...]
) -> int:
    return bounty_atomic * sum(cell.gain_bps for cell in cells) // (BPS * target_count)
