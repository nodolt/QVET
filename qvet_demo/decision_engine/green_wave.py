"""Virtual progression-band coordination for arterial platoons."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class PlatoonPrediction:
    source_node_id: str
    destination_node_id: str
    release_time_seconds: float
    distance_meters: float
    mean_speed_mps: float
    platoon_size: int

    def __post_init__(self) -> None:
        values = (self.release_time_seconds, self.distance_meters, self.mean_speed_mps)
        if not all(isfinite(value) for value in values):
            raise ValueError("platoon timing values must be finite")
        if self.distance_meters < 0.0 or self.mean_speed_mps < 0.0:
            raise ValueError("distance and speed must be non-negative")
        if self.platoon_size < 0:
            raise ValueError("platoon_size must be non-negative")


@dataclass(frozen=True, slots=True)
class ProgressionWindow:
    target_offset_seconds: float
    start_seconds: float
    end_seconds: float
    travel_time_seconds: float


class GreenWaveCoordinator:
    def __init__(self, *, cycle_seconds: float, minimum_speed_mps: float = 2.0) -> None:
        if cycle_seconds <= 0.0 or minimum_speed_mps <= 0.0:
            raise ValueError("cycle and minimum speed must be positive")
        self._cycle_seconds = cycle_seconds
        self._minimum_speed_mps = minimum_speed_mps

    def progression_window(
        self,
        prediction: PlatoonPrediction,
        *,
        window_seconds: float,
    ) -> ProgressionWindow:
        if window_seconds <= 0.0 or window_seconds > self._cycle_seconds:
            raise ValueError(
                "window_seconds must be positive and no longer than the cycle"
            )
        speed = max(prediction.mean_speed_mps, self._minimum_speed_mps)
        travel_time = prediction.distance_meters / speed
        target = (prediction.release_time_seconds + travel_time) % self._cycle_seconds
        half_window = window_seconds / 2.0
        return ProgressionWindow(
            target_offset_seconds=target,
            start_seconds=(target - half_window) % self._cycle_seconds,
            end_seconds=(target + half_window) % self._cycle_seconds,
            travel_time_seconds=travel_time,
        )

    def phase_bias(
        self,
        *,
        phase_offset_seconds: float,
        window: ProgressionWindow,
        platoon_size: int,
        maximum_bias: float = 10.0,
    ) -> float:
        delta = abs(phase_offset_seconds - window.target_offset_seconds)
        circular_delta = min(delta, self._cycle_seconds - delta)
        half_width = max(
            (window.end_seconds - window.start_seconds) % self._cycle_seconds / 2.0, 0.5
        )
        alignment = max(0.0, 1.0 - circular_delta / half_width)
        demand = min(max(platoon_size, 0) / 20.0, 1.0)
        return maximum_bias * alignment * demand
