"""Detection filtering and per-frame metrics for camera perception."""

from __future__ import annotations

from dataclasses import dataclass, field

from qvet_demo.config.camera_profile import CameraProfile
from qvet_demo.config.settings import VEHICLE_CLASSES
from qvet_demo.perception.counting_geometry import counting_anchor
from qvet_demo.perception.density_estimator import density_label, occupancy_label
from qvet_demo.perception.roi import point_in_polygon
from qvet_demo.perception.segment_counting import MultiLineCrossCounter
from qvet_demo.perception.tracking import TrackAgeRegistry, TrackTrailManager


@dataclass
class FrameMetrics:
    """Separated metrics for one video frame."""

    visible_vehicles_now: int = 0
    confirmed_tracks: int = 0
    total_crossed_all: int = 0
    crossed_by_line: dict[str, int] = field(default_factory=dict)
    lane_counts: dict[str, int] = field(default_factory=dict)
    lane_density: dict[str, str] = field(default_factory=dict)
    density_estimate: str = "low"  # legacy CSV column; same as occupancy_estimate
    occupancy_estimate: str = "low"
    class_counts: dict[str, int] = field(default_factory=lambda: {n: 0 for n in VEHICLE_CLASSES})
    active_track_ids: set[int] = field(default_factory=set)
    new_crossings: int = 0


@dataclass
class ProcessedDetection:
    """A detection that passed vehicle class + confidence filters."""

    x1: int
    y1: int
    x2: int
    y2: int
    center_x: int
    center_y: int
    class_name: str
    conf: float
    track_id: int | None
    in_roi: bool
    lane_id: str | None
    box_area: int
    rejected_reason: str | None = None
    draw_as_valid: bool = False
    draw_as_debug: bool = False
    trail: list[tuple[int, int]] | None = None
    count_x: int = 0
    count_y: int = 0
    just_crossed_line: str | None = None


class CameraPerceptionPipeline:
    """Filters detections using a camera profile (ROI, lanes, counting lines)."""

    def __init__(
        self,
        profile: CameraProfile,
        *,
        min_track_age: int,
        min_box_area: int,
        trail_length: int,
    ) -> None:
        self.profile = profile
        self.min_box_area = min_box_area
        self.line_counter = MultiLineCrossCounter(profile.counting_lines)
        self.track_ages = TrackAgeRegistry(min_track_age)
        self.trails = TrackTrailManager(trail_length)
        self._lane_ids = [lane.id for lane in profile.lanes]

    def _lane_for_point(self, cx: int, cy: int) -> str | None:
        for lane in self.profile.lanes:
            if point_in_polygon(cx, cy, lane.polygon):
                return lane.id
        return None

    def process_detections(
        self,
        *,
        boxes: list[list[float]],
        classes: list[float],
        confidences: list[float],
        track_ids: list[int | None],
        model: object,
        conf_threshold: float,
        is_vehicle_class_fn,
        debug_detections: bool,
    ) -> tuple[list[ProcessedDetection], FrameMetrics]:
        processed: list[ProcessedDetection] = []
        metrics = FrameMetrics()
        seen_track_ids: set[int] = set()
        lane_counts = {lane_id: 0 for lane_id in self._lane_ids}

        for cls_id, conf, box, track_id in zip(classes, confidences, boxes, track_ids):
            if float(conf) < conf_threshold:
                continue

            class_id = int(cls_id)
            ok_class, class_name = is_vehicle_class_fn(model, class_id)
            if not ok_class:
                continue

            x1, y1, x2, y2 = [int(v) for v in box]
            box_area = max(0, x2 - x1) * max(0, y2 - y1)
            center_x = (x1 + x2) // 2
            center_y = (y1 + y2) // 2
            count_x, count_y = counting_anchor(x1, y1, x2, y2)
            in_roi = point_in_polygon(count_x, count_y, self.profile.roi_polygon)
            lane_id = self._lane_for_point(count_x, count_y) if in_roi else None

            det = ProcessedDetection(
                x1=x1,
                y1=y1,
                x2=x2,
                y2=y2,
                center_x=center_x,
                center_y=center_y,
                count_x=count_x,
                count_y=count_y,
                class_name=class_name,
                conf=float(conf),
                track_id=int(track_id) if track_id is not None else None,
                in_roi=in_roi,
                lane_id=lane_id,
                box_area=box_area,
            )

            if box_area < self.min_box_area:
                det.rejected_reason = "small_box"
                if debug_detections:
                    det.draw_as_debug = True
                processed.append(det)
                continue

            if not in_roi:
                det.rejected_reason = "outside_roi"
                if debug_detections:
                    det.draw_as_debug = True
                processed.append(det)
                continue

            metrics.visible_vehicles_now += 1

            tid = det.track_id
            confirmed = False
            if tid is not None:
                seen_track_ids.add(tid)
                self.track_ages.bump(tid)
                confirmed = self.track_ages.is_confirmed(tid)
                if confirmed:
                    metrics.confirmed_tracks += 1
                    metrics.class_counts[class_name] += 1
                    det.trail = self.trails.push(tid, count_x, count_y)
                    if lane_id and lane_id in lane_counts:
                        lane_counts[lane_id] += 1
                    fired = self.line_counter.update(
                        tid, float(count_x), float(count_y), confirmed=True
                    )
                    for line_id, did_cross in fired.items():
                        if did_cross:
                            metrics.new_crossings += 1
                            det.just_crossed_line = line_id
                else:
                    self.line_counter.update(
                        tid, float(count_x), float(count_y), confirmed=False
                    )
            else:
                metrics.class_counts[class_name] += 1
                if lane_id and lane_id in lane_counts:
                    lane_counts[lane_id] += 1

            det.draw_as_valid = True
            processed.append(det)

        self.track_ages.end_frame(seen_track_ids)
        self.line_counter.prune_stale(seen_track_ids)
        self.trails.prune_stale(seen_track_ids)

        metrics.active_track_ids = seen_track_ids
        metrics.crossed_by_line = self.line_counter.counts()
        metrics.total_crossed_all = self.line_counter.total_all
        metrics.lane_counts = lane_counts
        metrics.lane_density = {lid: density_label(c) for lid, c in lane_counts.items()}
        metrics.occupancy_estimate = occupancy_label(metrics.confirmed_tracks)
        metrics.density_estimate = metrics.occupancy_estimate
        return processed, metrics
