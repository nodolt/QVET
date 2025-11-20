"""Frame-level radar perception composition."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_demo.perception.radar.clustering import RadarDbscan
from qvet_demo.perception.radar.models import RadarCluster, RadarFrame, TrackedObject
from qvet_demo.perception.radar.tracking import MultiObjectTracker


@dataclass(frozen=True, slots=True)
class RadarPerceptionResult:
    timestamp_us: int
    clusters: tuple[RadarCluster, ...]
    tracks: tuple[TrackedObject, ...]


class RadarPerceptionPipeline:
    def __init__(self, clusterer: RadarDbscan, tracker: MultiObjectTracker) -> None:
        self._clusterer = clusterer
        self._tracker = tracker

    def process(self, frame: RadarFrame) -> RadarPerceptionResult:
        clusters = self._clusterer.cluster(frame.points)
        tracks = self._tracker.update(clusters, timestamp_us=frame.timestamp_us)
        return RadarPerceptionResult(frame.timestamp_us, clusters, tracks)
