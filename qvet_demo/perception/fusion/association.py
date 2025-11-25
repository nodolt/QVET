"""Global camera-radar association using GIoU and Mahalanobis cost."""

from __future__ import annotations

from math import sqrt

from qvet_demo.perception.fusion.models import (
    BoundingBox2D,
    CameraDetection,
    FusedTrack,
    ProjectedRadarTrack,
)


def generalized_iou(first: BoundingBox2D, second: BoundingBox2D) -> float:
    intersection_left = max(first.left, second.left)
    intersection_top = max(first.top, second.top)
    intersection_right = min(first.right, second.right)
    intersection_bottom = min(first.bottom, second.bottom)
    intersection_width = max(0.0, intersection_right - intersection_left)
    intersection_height = max(0.0, intersection_bottom - intersection_top)
    intersection = intersection_width * intersection_height
    union = first.area + second.area - intersection
    iou = intersection / union if union > 0.0 else 0.0

    enclosure_left = min(first.left, second.left)
    enclosure_top = min(first.top, second.top)
    enclosure_right = max(first.right, second.right)
    enclosure_bottom = max(first.bottom, second.bottom)
    enclosure_area = (enclosure_right - enclosure_left) * (
        enclosure_bottom - enclosure_top
    )
    return iou - (
        (enclosure_area - union) / enclosure_area if enclosure_area > 0.0 else 0.0
    )


def _mahalanobis_distance(
    first: tuple[float, float],
    second: tuple[float, float],
    covariance: tuple[tuple[float, float], tuple[float, float]],
) -> float:
    a, b = covariance[0]
    c, d = covariance[1]
    determinant = a * d - b * c
    if determinant <= 1e-9:
        raise ValueError("image covariance must be positive definite")
    inverse = ((d / determinant, -b / determinant), (-c / determinant, a / determinant))
    dx = first[0] - second[0]
    dy = first[1] - second[1]
    squared = dx * (inverse[0][0] * dx + inverse[0][1] * dy) + dy * (
        inverse[1][0] * dx + inverse[1][1] * dy
    )
    return sqrt(max(squared, 0.0))


def _hungarian(costs: tuple[tuple[float, ...], ...]) -> tuple[tuple[int, int], ...]:
    if not costs or not costs[0]:
        return ()
    row_count = len(costs)
    column_count = len(costs[0])
    if any(len(row) != column_count for row in costs):
        raise ValueError("cost matrix must be rectangular")
    transposed = row_count > column_count
    matrix = (
        tuple(
            tuple(costs[row][column] for row in range(row_count))
            for column in range(column_count)
        )
        if transposed
        else costs
    )
    rows = len(matrix)
    columns = len(matrix[0])
    row_potential = [0.0] * (rows + 1)
    column_potential = [0.0] * (columns + 1)
    matching = [0] * (columns + 1)
    predecessor = [0] * (columns + 1)

    for row in range(1, rows + 1):
        matching[0] = row
        minimum = [float("inf")] * (columns + 1)
        used = [False] * (columns + 1)
        column = 0
        while True:
            used[column] = True
            matched_row = matching[column]
            delta = float("inf")
            next_column = 0
            for candidate in range(1, columns + 1):
                if used[candidate]:
                    continue
                reduced = (
                    matrix[matched_row - 1][candidate - 1]
                    - row_potential[matched_row]
                    - column_potential[candidate]
                )
                if reduced < minimum[candidate]:
                    minimum[candidate] = reduced
                    predecessor[candidate] = column
                if minimum[candidate] < delta:
                    delta = minimum[candidate]
                    next_column = candidate
            for candidate in range(columns + 1):
                if used[candidate]:
                    row_potential[matching[candidate]] += delta
                    column_potential[candidate] -= delta
                else:
                    minimum[candidate] -= delta
            column = next_column
            if matching[column] == 0:
                break
        while True:
            previous = predecessor[column]
            matching[column] = matching[previous]
            column = previous
            if column == 0:
                break

    pairs = tuple(
        (matching[column] - 1, column - 1)
        for column in range(1, columns + 1)
        if matching[column]
    )
    if transposed:
        return tuple((column, row) for row, column in pairs)
    return pairs


class CameraRadarFusion:
    def __init__(
        self,
        *,
        giou_weight: float = 1.0,
        mahalanobis_weight: float = 0.05,
        maximum_cost: float = 2.0,
    ) -> None:
        if giou_weight < 0.0 or mahalanobis_weight < 0.0 or maximum_cost < 0.0:
            raise ValueError("fusion weights and maximum_cost must be non-negative")
        self._giou_weight = giou_weight
        self._mahalanobis_weight = mahalanobis_weight
        self._maximum_cost = maximum_cost

    def _cost(self, camera: CameraDetection, radar: ProjectedRadarTrack) -> float:
        overlap_cost = 1.0 - generalized_iou(camera.bounding_box, radar.projected_box)
        spatial_cost = _mahalanobis_distance(
            camera.bounding_box.center,
            radar.projected_box.center,
            radar.image_covariance,
        )
        return (
            self._giou_weight * overlap_cost + self._mahalanobis_weight * spatial_cost
        )

    def fuse(
        self,
        camera_detections: tuple[CameraDetection, ...],
        radar_tracks: tuple[ProjectedRadarTrack, ...],
        *,
        timestamp_us: int,
    ) -> tuple[FusedTrack, ...]:
        costs = tuple(
            tuple(self._cost(camera, radar) for radar in radar_tracks)
            for camera in camera_detections
        )
        associations = _hungarian(costs)
        fused: list[tuple[int, FusedTrack]] = []
        for camera_index, radar_index in associations:
            cost = costs[camera_index][radar_index]
            if cost > self._maximum_cost:
                continue
            camera = camera_detections[camera_index]
            radar = radar_tracks[radar_index]
            fused.append(
                (
                    camera_index,
                    FusedTrack(
                        track_id=radar.track_id,
                        timestamp_us=timestamp_us,
                        centroid_3d=radar.centroid_3d,
                        bounding_volume_m=radar.bounding_volume_m,
                        approach_lane=radar.approach_lane,
                        velocity_2d=radar.velocity_2d,
                        classification=camera.classification,
                        classification_confidence=camera.confidence,
                        association_cost=cost,
                    ),
                )
            )
        return tuple(item for _, item in sorted(fused, key=lambda pair: pair[0]))
