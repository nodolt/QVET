"""Radar frame transforms, Doppler compensation, and landmark aggregation."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

from qvet_autonomy.contracts.mobile_pose import Quaternion, Vector3
from qvet_autonomy.contracts.world_tile import WorldFeatureV1
from qvet_autonomy.localization.pose import InterpolatedPose

Point3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class RigidTransform:
    translation_xyz_m: Point3 = (0.0, 0.0, 0.0)
    rotation_xyzw: Quaternion = (0.0, 0.0, 0.0, 1.0)

    def __post_init__(self) -> None:
        if not all(
            math.isfinite(value)
            for value in (*self.translation_xyz_m, *self.rotation_xyzw)
        ):
            raise ValueError("rigid transform values must be finite")
        magnitude = math.sqrt(sum(value * value for value in self.rotation_xyzw))
        if not 0.999 <= magnitude <= 1.001:
            raise ValueError("rigid transform quaternion must be normalized")

    def apply_point(self, point: Point3) -> Point3:
        rotated = _rotate_vector(point, self.rotation_xyzw)
        return (
            rotated[0] + self.translation_xyz_m[0],
            rotated[1] + self.translation_xyz_m[1],
            rotated[2] + self.translation_xyz_m[2],
        )

    def rotate_vector(self, vector: Vector3) -> Vector3:
        return _rotate_vector(vector, self.rotation_xyzw)


@dataclass(frozen=True, slots=True)
class StaticPointObservation:
    position_enu_m: Point3
    time_ns: int
    confidence: float
    compensated_radial_velocity_mps: float


@dataclass(slots=True)
class _LandmarkAccumulator:
    sum_x_m: float
    sum_y_m: float
    sum_z_m: float
    confidence_sum: float
    observation_count: int
    first_seen_ns: int
    last_seen_ns: int

    @property
    def centroid(self) -> Point3:
        return (
            self.sum_x_m / self.observation_count,
            self.sum_y_m / self.observation_count,
            self.sum_z_m / self.observation_count,
        )

    def add(self, observation: StaticPointObservation) -> None:
        self.sum_x_m += observation.position_enu_m[0]
        self.sum_y_m += observation.position_enu_m[1]
        self.sum_z_m += observation.position_enu_m[2]
        self.confidence_sum += observation.confidence
        self.observation_count += 1
        self.first_seen_ns = min(self.first_seen_ns, observation.time_ns)
        self.last_seen_ns = max(self.last_seen_ns, observation.time_ns)


def compensate_radial_velocity(
    *,
    radial_velocity_mps: float,
    ego_velocity_enu_mps: Vector3,
    ray_unit_enu: Vector3,
) -> float:
    if not all(
        math.isfinite(value)
        for value in (
            radial_velocity_mps,
            *ego_velocity_enu_mps,
            *ray_unit_enu,
        )
    ):
        raise ValueError("Doppler compensation inputs must be finite")
    ray_norm = math.sqrt(sum(value * value for value in ray_unit_enu))
    if not 0.999 <= ray_norm <= 1.001:
        raise ValueError("ray_unit_enu must be normalized")
    ego_projection_mps = sum(
        ego_velocity_enu_mps[index] * ray_unit_enu[index]
        for index in range(3)
    )
    return radial_velocity_mps + ego_projection_mps


def is_static_reflection(
    compensated_radial_velocity_mps: float, *, threshold_mps: float = 0.25
) -> bool:
    if threshold_mps <= 0.0 or not math.isfinite(threshold_mps):
        raise ValueError("static velocity threshold must be finite and positive")
    return abs(compensated_radial_velocity_mps) < threshold_mps


def localize_radar_point(
    *,
    point_radar_m: Point3,
    radial_velocity_mps: float,
    confidence: float,
    pose: InterpolatedPose,
    pose_position_enu_m: Point3,
    radar_to_device: RigidTransform,
    device_to_vehicle: RigidTransform,
) -> StaticPointObservation | None:
    point_device = radar_to_device.apply_point(point_radar_m)
    point_vehicle = device_to_vehicle.apply_point(point_device)
    ray_device = radar_to_device.rotate_vector(point_radar_m)
    ray_vehicle = device_to_vehicle.rotate_vector(ray_device)
    point_enu_offset = _vehicle_to_enu(ray_vehicle, pose.orientation_enu_xyzw)
    ray_unit_enu = _normalize(point_enu_offset)
    compensated = compensate_radial_velocity(
        radial_velocity_mps=radial_velocity_mps,
        ego_velocity_enu_mps=pose.velocity_enu_mps,
        ray_unit_enu=ray_unit_enu,
    )
    if not is_static_reflection(compensated):
        return None
    point_enu = _vehicle_to_enu(point_vehicle, pose.orientation_enu_xyzw)
    return StaticPointObservation(
        position_enu_m=(
            pose_position_enu_m[0] + point_enu[0],
            pose_position_enu_m[1] + point_enu[1],
            pose_position_enu_m[2] + point_enu[2],
        ),
        time_ns=pose.time_ns,
        confidence=confidence,
        compensated_radial_velocity_mps=compensated,
    )


def cluster_static_landmarks(
    observations: tuple[StaticPointObservation, ...],
    *,
    session_id: str,
    chunk_ids: tuple[str, ...],
    cluster_radius_m: float = 1.25,
    minimum_observations: int = 3,
) -> tuple[WorldFeatureV1, ...]:
    if cluster_radius_m <= 0.0 or minimum_observations <= 0:
        raise ValueError("landmark clustering bounds must be positive")
    ordered = tuple(
        sorted(
            observations,
            key=lambda observation: (
                observation.time_ns,
                observation.position_enu_m,
            ),
        )
    )
    accumulators: list[_LandmarkAccumulator] = []
    for observation in ordered:
        nearest: _LandmarkAccumulator | None = None
        nearest_distance_m = cluster_radius_m
        for accumulator in accumulators:
            distance_m = _distance(accumulator.centroid, observation.position_enu_m)
            if distance_m <= nearest_distance_m:
                nearest = accumulator
                nearest_distance_m = distance_m
        if nearest is None:
            accumulators.append(
                _LandmarkAccumulator(
                    sum_x_m=observation.position_enu_m[0],
                    sum_y_m=observation.position_enu_m[1],
                    sum_z_m=observation.position_enu_m[2],
                    confidence_sum=observation.confidence,
                    observation_count=1,
                    first_seen_ns=observation.time_ns,
                    last_seen_ns=observation.time_ns,
                )
            )
        else:
            nearest.add(observation)
    persistent = tuple(
        accumulator
        for accumulator in accumulators
        if accumulator.observation_count >= minimum_observations
    )
    persistent = tuple(sorted(persistent, key=lambda item: item.centroid))
    return tuple(
        _to_world_feature(accumulator, session_id, chunk_ids)
        for accumulator in persistent
    )


def _to_world_feature(
    accumulator: _LandmarkAccumulator,
    session_id: str,
    chunk_ids: tuple[str, ...],
) -> WorldFeatureV1:
    centroid = accumulator.centroid
    rounded = tuple(round(value, 6) for value in centroid)
    identity = hashlib.sha256(
        f"{rounded[0]:.3f}:{rounded[1]:.3f}:{rounded[2]:.3f}".encode("ascii")
    ).hexdigest()[:20]
    mean_confidence = accumulator.confidence_sum / accumulator.observation_count
    persistence = min(1.0, accumulator.observation_count / 5.0)
    return WorldFeatureV1(
        feature_id=f"landmark:{identity}",
        feature_type="STATIC_RADAR_LANDMARK",
        coordinate_frame="local_enu",
        geometry_xyz_m=((rounded[0], rounded[1], rounded[2]),),
        first_seen_ns=accumulator.first_seen_ns,
        last_seen_ns=accumulator.last_seen_ns,
        observation_count=accumulator.observation_count,
        confidence=min(1.0, mean_confidence * persistence),
        status="PUBLISHED",
        source_session_ids=(session_id,),
        source_chunk_ids=chunk_ids,
    )


def _vehicle_to_enu(vector: Vector3, orientation: Quaternion) -> Vector3:
    return _rotate_vector(vector, orientation)


def _rotate_vector(vector: Vector3, quaternion: Quaternion) -> Vector3:
    x, y, z, w = quaternion
    vector_x, vector_y, vector_z = vector
    cross_x = y * vector_z - z * vector_y
    cross_y = z * vector_x - x * vector_z
    cross_z = x * vector_y - y * vector_x
    second_cross_x = y * cross_z - z * cross_y
    second_cross_y = z * cross_x - x * cross_z
    second_cross_z = x * cross_y - y * cross_x
    return (
        vector_x + 2.0 * (w * cross_x + second_cross_x),
        vector_y + 2.0 * (w * cross_y + second_cross_y),
        vector_z + 2.0 * (w * cross_z + second_cross_z),
    )


def _normalize(vector: Vector3) -> Vector3:
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0.0:
        raise ValueError("radar point range must be positive")
    return (
        vector[0] / magnitude,
        vector[1] / magnitude,
        vector[2] / magnitude,
    )


def _distance(left: Point3, right: Point3) -> float:
    return math.sqrt(sum((left[index] - right[index]) ** 2 for index in range(3)))
