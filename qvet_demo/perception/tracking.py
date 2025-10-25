"""Vehicle tracking helpers for camera perception."""

from __future__ import annotations

from collections import deque
from typing import Literal

CountDirection = Literal["any", "up", "down"]


class TrackAgeRegistry:
    """Tracks how many frames each ID has been continuously observed in ROI."""

    def __init__(self, min_age: int) -> None:
        self.min_age = max(1, min_age)
        self._ages: dict[int, int] = {}

    def bump(self, track_id: int) -> int:
        """Increment per-frame age for a track seen this frame; return new age."""
        self._ages[track_id] = self._ages.get(track_id, 0) + 1
        return self._ages[track_id]

    def is_confirmed(self, track_id: int) -> bool:
        return self._ages.get(track_id, 0) >= self.min_age

    def end_frame(self, active_ids: set[int]) -> None:
        """Drop tracks that were not seen this frame."""
        for tid in list(self._ages):
            if tid not in active_ids:
                self._ages.pop(tid, None)


class LineCrossCounter:
    """Counts each tracked vehicle once when crossing a horizontal line in the chosen direction."""

    def __init__(self, line_y: int, direction: CountDirection = "any") -> None:
        self.line_y = line_y
        self.direction = direction
        self.total_count = 0
        self._counted_ids: set[int] = set()
        self._last_center_y: dict[int, float] = {}

    def update(
        self,
        track_id: int,
        center_y: float,
        *,
        confirmed: bool,
    ) -> bool:
        previous_y = self._last_center_y.get(track_id)
        self._last_center_y[track_id] = center_y

        if track_id in self._counted_ids or previous_y is None:
            return False
        if not confirmed:
            return False

        crossed_down = previous_y < self.line_y <= center_y
        crossed_up = previous_y > self.line_y >= center_y

        if self.direction == "down":
            crossed = crossed_down
        elif self.direction == "up":
            crossed = crossed_up
        else:
            crossed = crossed_down or crossed_up

        if crossed:
            self._counted_ids.add(track_id)
            self.total_count += 1
            return True
        return False

    def prune_stale(self, active_ids: set[int], max_stale_frames: int = 300) -> None:
        stale = [tid for tid in self._last_center_y if tid not in active_ids]
        if len(stale) > max_stale_frames:
            for tid in stale[: len(stale) - max_stale_frames]:
                self._last_center_y.pop(tid, None)


class TrackTrailManager:
    """Stores recent center points per track for short motion trails."""

    def __init__(self, max_len: int) -> None:
        self.max_len = max_len
        self._trails: dict[int, deque[tuple[int, int]]] = {}

    def push(self, track_id: int, center_x: int, center_y: int) -> list[tuple[int, int]]:
        if track_id not in self._trails:
            self._trails[track_id] = deque(maxlen=self.max_len)
        self._trails[track_id].append((center_x, center_y))
        return list(self._trails[track_id])

    def prune_stale(self, active_ids: set[int], max_stale: int = 300) -> None:
        stale = [tid for tid in self._trails if tid not in active_ids]
        if len(stale) > max_stale:
            for tid in stale[: len(stale) - max_stale]:
                self._trails.pop(tid, None)
