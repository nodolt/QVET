"""Per-line segment crossing counters."""

from __future__ import annotations

from qvet_demo.config.camera_profile import CountingLineConfig
from qvet_demo.perception.line_geometry import crossed_segment, line_side


class SegmentLineCounter:
    """Count each track once per line when crossing a segment in the configured direction."""

    def __init__(self, config: CountingLineConfig) -> None:
        self.config = config
        self.total_count = 0
        self._counted_ids: set[int] = set()
        self._last_side: dict[int, float] = {}

    @property
    def line_id(self) -> str:
        return self.config.id

    def update(self, track_id: int, center_x: float, center_y: float, *, confirmed: bool) -> bool:
        curr = line_side(center_x, center_y, self.config.start, self.config.end)
        prev = self._last_side.get(track_id)
        self._last_side[track_id] = curr

        if track_id in self._counted_ids or prev is None:
            return False
        if not confirmed:
            return False
        if crossed_segment(prev, curr, self.config.direction):
            self._counted_ids.add(track_id)
            self.total_count += 1
            return True
        return False

    def prune_stale(self, active_ids: set[int], max_stale: int = 300) -> None:
        stale = [tid for tid in self._last_side if tid not in active_ids]
        if len(stale) > max_stale:
            for tid in stale[: len(stale) - max_stale]:
                self._last_side.pop(tid, None)


class MultiLineCrossCounter:
    """Independent crossing counters for each configured counting line."""

    def __init__(self, lines: list[CountingLineConfig]) -> None:
        self._counters = {line.id: SegmentLineCounter(line) for line in lines}

    def update(
        self,
        track_id: int,
        center_x: float,
        center_y: float,
        *,
        confirmed: bool,
    ) -> dict[str, bool]:
        fired: dict[str, bool] = {}
        for line_id, counter in self._counters.items():
            fired[line_id] = counter.update(track_id, center_x, center_y, confirmed=confirmed)
        return fired

    def counts(self) -> dict[str, int]:
        return {line_id: c.total_count for line_id, c in self._counters.items()}

    @property
    def total_all(self) -> int:
        return sum(c.total_count for c in self._counters.values())

    def prune_stale(self, active_ids: set[int]) -> None:
        for counter in self._counters.values():
            counter.prune_stale(active_ids)
