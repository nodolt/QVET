"""Seeded synthetic FMCW radar stream for adverse-weather testing."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot
from random import Random

from qvet_demo.perception.radar.models import RadarFrame, RadarPoint


class WeatherCondition(str, Enum):
    CLEAR = "clear"
    HEAVY_RAIN = "heavy_rain"
    SNOW = "snow"
    FOG = "fog"


@dataclass(frozen=True, slots=True)
class SyntheticTarget:
    target_id: str
    x: float
    y: float
    vx: float
    vy: float
    rcs_dbsm: float
    z: float = 0.8
    points_per_target: int = 10


@dataclass(frozen=True, slots=True)
class _WeatherModel:
    position_noise: float
    velocity_noise: float
    snr_loss: float
    clutter_points: int


_WEATHER = {
    WeatherCondition.CLEAR: _WeatherModel(0.08, 0.05, 0.0, 2),
    WeatherCondition.HEAVY_RAIN: _WeatherModel(0.18, 0.12, 4.0, 10),
    WeatherCondition.SNOW: _WeatherModel(0.25, 0.18, 6.0, 16),
    WeatherCondition.FOG: _WeatherModel(0.1, 0.07, 1.0, 4),
}


class SyntheticRadarGenerator:
    def __init__(self, *, seed: int) -> None:
        self._seed = seed

    def frame(
        self,
        targets: tuple[SyntheticTarget, ...],
        *,
        timestamp_us: int,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> RadarFrame:
        random = Random((self._seed << 32) ^ timestamp_us)
        model = _WEATHER[weather]
        points: list[RadarPoint] = []
        for target in sorted(targets, key=lambda item: item.target_id):
            range_m = max(hypot(target.x, target.y), 0.1)
            radial_velocity = (target.x * target.vx + target.y * target.vy) / range_m
            base_snr = max(
                8.0, 28.0 + target.rcs_dbsm - 20.0 * (range_m / 100.0) - model.snr_loss
            )
            for _ in range(target.points_per_target):
                points.append(
                    RadarPoint.from_cartesian(
                        target.x + random.gauss(0.0, model.position_noise),
                        target.y + random.gauss(0.0, model.position_noise),
                        max(
                            0.12,
                            target.z + random.gauss(0.0, model.position_noise / 2.0),
                        ),
                        radial_velocity + random.gauss(0.0, model.velocity_noise),
                        target.rcs_dbsm + random.gauss(0.0, 0.8),
                        base_snr + random.gauss(0.0, 1.0),
                    )
                )
        for _ in range(model.clutter_points):
            points.append(
                RadarPoint.from_cartesian(
                    random.uniform(1.0, 100.0),
                    random.uniform(-30.0, 30.0),
                    random.uniform(0.0, 0.08),
                    random.gauss(0.0, 0.3),
                    random.uniform(-25.0, -5.0),
                    random.uniform(0.0, 5.0),
                )
            )
        return RadarFrame(timestamp_us=timestamp_us, points=tuple(points))
