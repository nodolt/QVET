"""Deterministic mast-arm radar ground-plane and lane-axis calibration."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from math import asin, atan2, cos, degrees, pi, radians, sin
from pathlib import Path
from random import Random
from typing import TypeAlias, cast

import numpy as np
import numpy.typing as npt
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.signature import Signature

from qvet_demo.perception.radar.models import RadarPoint
from qvet_demo.telemetry.solana_attestation import JsonValue, canonical_json

FloatArray: TypeAlias = npt.NDArray[np.float64]
Artifact: TypeAlias = dict[str, JsonValue]


def _rotation_x(angle: float) -> FloatArray:
    cosine, sine = cos(angle), sin(angle)
    return np.array(
        ((1.0, 0.0, 0.0), (0.0, cosine, -sine), (0.0, sine, cosine)),
        dtype=np.float64,
    )


def _rotation_y(angle: float) -> FloatArray:
    cosine, sine = cos(angle), sin(angle)
    return np.array(
        ((cosine, 0.0, sine), (0.0, 1.0, 0.0), (-sine, 0.0, cosine)),
        dtype=np.float64,
    )


def _rotation_z(angle: float) -> FloatArray:
    cosine, sine = cos(angle), sin(angle)
    return np.array(
        ((cosine, -sine, 0.0), (sine, cosine, 0.0), (0.0, 0.0, 1.0)),
        dtype=np.float64,
    )


def _rotation(roll_rad: float, pitch_rad: float, yaw_rad: float) -> FloatArray:
    return _rotation_z(yaw_rad) @ _rotation_y(pitch_rad) @ _rotation_x(roll_rad)


def _matrix_tuple(matrix: FloatArray) -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(round(float(value), 12) for value in row) for row in matrix)


@dataclass(frozen=True, slots=True)
class ApproachLanePolygon:
    approach: str
    points: tuple[tuple[float, float], ...]

    def to_artifact(self) -> Artifact:
        return {
            "approach": self.approach,
            "points": [[x, y] for x, y in self.points],
        }


@dataclass(frozen=True, slots=True)
class CalibrationProfile:
    profile_id: str
    mounting_height_m: float
    pitch_deg: float
    roll_deg: float
    yaw_deg: float
    ground_rmse_m: float
    radar_to_intersection: tuple[tuple[float, ...], ...]
    ground_homography: tuple[tuple[float, ...], ...]
    approach_lane_polygons: tuple[ApproachLanePolygon, ...]
    signer_public_key: str
    signer_role: str
    signature: str

    def unsigned_artifact(self) -> Artifact:
        return {
            "schema": "qvet.calibration.v1",
            "profileId": self.profile_id,
            "mountingHeightM": self.mounting_height_m,
            "pitchDeg": self.pitch_deg,
            "rollDeg": self.roll_deg,
            "yawDeg": self.yaw_deg,
            "groundRmseM": self.ground_rmse_m,
            "radarToIntersection": [list(row) for row in self.radar_to_intersection],
            "groundHomography": [list(row) for row in self.ground_homography],
            "approachLanePolygons": [
                polygon.to_artifact() for polygon in self.approach_lane_polygons
            ],
            "signerPublicKey": self.signer_public_key,
            "signerRole": self.signer_role,
        }

    def to_artifact(self) -> Artifact:
        return {**self.unsigned_artifact(), "signature": self.signature}

    def write(self, path: str | Path) -> Path:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(self.to_artifact(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return destination


class RadarAutoCalibrator:
    """Estimate 6-8 m fixed radar orientation from stationary scene returns."""

    def __init__(
        self,
        *,
        seed: int,
        ground_threshold_m: float = 0.09,
        ransac_iterations: int = 300,
    ) -> None:
        if ground_threshold_m <= 0.0 or ransac_iterations <= 0:
            raise ValueError("calibration thresholds and iterations must be positive")
        self.seed = seed
        self.ground_threshold_m = ground_threshold_m
        self.ransac_iterations = ransac_iterations

    def calibrate(
        self,
        points: tuple[RadarPoint, ...],
        *,
        mounting_height_m: float,
        signing_seed: bytes,
        signer_role: str = "test",
    ) -> CalibrationProfile:
        if not 6.0 <= mounting_height_m <= 8.0:
            raise ValueError("mast-arm mounting height must be within [6, 8] meters")
        if len(signing_seed) != 32:
            raise ValueError("calibration signing seed must contain 32 bytes")
        if signer_role not in {"test", "bench", "hardware"}:
            raise ValueError("signer role must be test, bench, or hardware")
        stationary = tuple(
            point
            for point in points
            if abs(point.radial_velocity_mps) <= 0.35 and point.snr_db >= 8.0
        )
        if len(stationary) < 24:
            raise ValueError("calibration requires at least 24 stationary radar returns")
        coordinates = np.asarray(
            [point.cartesian for point in stationary], dtype=np.float64
        )
        normal, _offset, inliers = self._fit_ground_plane(
            coordinates, mounting_height_m
        )
        pitch_rad = asin(float(np.clip(-normal[0], -1.0, 1.0)))
        roll_rad = atan2(float(normal[1]), float(normal[2]))
        leveled_rotation = _rotation_y(pitch_rad) @ _rotation_x(roll_rad)
        yaw_rad = self._estimate_yaw(coordinates, inliers, leveled_rotation)
        transform_rotation = _rotation(roll_rad, pitch_rad, yaw_rad)
        transform = np.eye(4, dtype=np.float64)
        transform[:3, :3] = transform_rotation
        transform[:3, 3] = np.array((0.0, 0.0, mounting_height_m))

        transformed_ground = (
            transform_rotation @ coordinates[inliers].T
        ).T + transform[:3, 3]
        ground_rmse = float(np.sqrt(np.mean(np.square(transformed_ground[:, 2]))))
        projected = (transform_rotation @ coordinates.T).T + transform[:3, 3]
        polygons = self._build_lane_polygons(projected)
        homography = np.array(
            (
                (transform[0, 0], transform[0, 1], transform[0, 3]),
                (transform[1, 0], transform[1, 1], transform[1, 3]),
                (0.0, 0.0, 1.0),
            ),
            dtype=np.float64,
        )
        keypair = Keypair.from_seed(signing_seed)
        values: Artifact = {
            "schema": "qvet.calibration.v1",
            "mountingHeightM": round(mounting_height_m, 6),
            "pitchDeg": round(degrees(pitch_rad), 6),
            "rollDeg": round(degrees(roll_rad), 6),
            "yawDeg": round(degrees(yaw_rad), 6),
            "groundRmseM": round(ground_rmse, 6),
            "radarToIntersection": [list(row) for row in _matrix_tuple(transform)],
            "groundHomography": [list(row) for row in _matrix_tuple(homography)],
            "approachLanePolygons": [polygon.to_artifact() for polygon in polygons],
            "signerPublicKey": str(keypair.pubkey()),
            "signerRole": signer_role,
        }
        profile_id = hashlib.sha256(canonical_json(values).encode("utf-8")).hexdigest()[:24]
        values["profileId"] = profile_id
        signature = str(keypair.sign_message(canonical_json(values).encode("utf-8")))
        return CalibrationProfile(
            profile_id=profile_id,
            mounting_height_m=cast(float, values["mountingHeightM"]),
            pitch_deg=cast(float, values["pitchDeg"]),
            roll_deg=cast(float, values["rollDeg"]),
            yaw_deg=cast(float, values["yawDeg"]),
            ground_rmse_m=cast(float, values["groundRmseM"]),
            radar_to_intersection=_matrix_tuple(transform),
            ground_homography=_matrix_tuple(homography),
            approach_lane_polygons=polygons,
            signer_public_key=str(keypair.pubkey()),
            signer_role=signer_role,
            signature=signature,
        )

    def project(
        self, point: RadarPoint, profile: CalibrationProfile
    ) -> tuple[float, float, float]:
        transform = np.asarray(profile.radar_to_intersection, dtype=np.float64)
        source = np.array((*point.cartesian, 1.0), dtype=np.float64)
        projected = transform @ source
        return cast(
            tuple[float, float, float], tuple(float(value) for value in projected[:3])
        )

    def _fit_ground_plane(
        self, coordinates: FloatArray, mounting_height_m: float
    ) -> tuple[FloatArray, float, npt.NDArray[np.bool_]]:
        random = Random(self.seed)
        best_mask: npt.NDArray[np.bool_] | None = None
        best_residual = float("inf")
        best_height_error = float("inf")
        for _ in range(self.ransac_iterations):
            indices = random.sample(range(len(coordinates)), 3)
            first, second, third = coordinates[indices]
            normal = np.cross(second - first, third - first)
            norm = float(np.linalg.norm(normal))
            if norm < 1e-9:
                continue
            normal /= norm
            offset = -float(normal @ first)
            distances = np.abs(coordinates @ normal + offset)
            mask = distances <= self.ground_threshold_m
            count = int(np.count_nonzero(mask))
            if count < 12:
                continue
            residual = float(np.mean(distances[mask]))
            height_error = abs(abs(offset) - mounting_height_m)
            if best_mask is None or height_error < best_height_error - 0.1 or (
                abs(height_error - best_height_error) <= 0.1
                and (
                    count > int(np.count_nonzero(best_mask))
                    or (
                        count == int(np.count_nonzero(best_mask))
                        and residual < best_residual
                    )
                )
            ):
                best_mask = mask
                best_residual = residual
                best_height_error = height_error
        if best_mask is None:
            raise ValueError("unable to identify a stable road ground plane")
        inlier_points = coordinates[best_mask]
        centroid = np.mean(inlier_points, axis=0)
        _, _, vectors = np.linalg.svd(inlier_points - centroid, full_matrices=False)
        normal = vectors[-1]
        if normal[2] < 0.0:
            normal = -normal
        offset = -float(normal @ centroid)
        distances = np.abs(coordinates @ normal + offset)
        refined_mask = distances <= self.ground_threshold_m
        return normal, offset, refined_mask

    @staticmethod
    def _estimate_yaw(
        coordinates: FloatArray,
        ground_inliers: npt.NDArray[np.bool_],
        leveled_rotation: FloatArray,
    ) -> float:
        candidates = coordinates[~ground_inliers]
        if len(candidates) < 8:
            candidates = coordinates
        leveled = (leveled_rotation @ candidates.T).T[:, :2]
        centered = leveled - np.mean(leveled, axis=0)
        covariance = centered.T @ centered
        eigenvalues, eigenvectors = np.linalg.eigh(covariance)
        direction = eigenvectors[:, int(np.argmax(eigenvalues))]
        yaw = -atan2(float(direction[1]), float(direction[0]))
        while yaw > pi / 2:
            yaw -= pi
        while yaw < -pi / 2:
            yaw += pi
        return yaw

    @staticmethod
    def _build_lane_polygons(
        projected: FloatArray,
    ) -> tuple[ApproachLanePolygon, ...]:
        extent = max(20.0, min(150.0, float(np.percentile(np.abs(projected[:, :2]), 95))))
        near, lane_width = 2.0, 4.0
        return (
            ApproachLanePolygon("east", ((near, -lane_width), (extent, -lane_width), (extent, 0.0), (near, 0.0))),
            ApproachLanePolygon("west", ((-extent, 0.0), (-near, 0.0), (-near, lane_width), (-extent, lane_width))),
            ApproachLanePolygon("north", ((0.0, near), (lane_width, near), (lane_width, extent), (0.0, extent))),
            ApproachLanePolygon("south", ((-lane_width, -extent), (0.0, -extent), (0.0, -near), (-lane_width, -near))),
        )


def verify_calibration_profile(artifact: Artifact) -> bool:
    signature_value = artifact.get("signature")
    public_key_value = artifact.get("signerPublicKey")
    if not isinstance(signature_value, str) or not isinstance(public_key_value, str):
        return False
    unsigned = {key: value for key, value in artifact.items() if key != "signature"}
    try:
        return Signature.from_string(signature_value).verify(
            Pubkey.from_string(public_key_value),
            canonical_json(unsigned).encode("utf-8"),
        )
    except ValueError:
        return False


def generate_calibration_capture(
    *,
    mounting_height_m: float,
    pitch_deg: float,
    roll_deg: float,
    yaw_deg: float,
    seed: int,
) -> tuple[RadarPoint, ...]:
    """Generate a seeded ground and roadside clutter capture for bench calibration."""
    random = Random(seed)
    rotation = _rotation(radians(roll_deg), radians(pitch_deg), radians(yaw_deg))
    translation = np.array((0.0, 0.0, mounting_height_m), dtype=np.float64)
    world_points: list[tuple[float, float, float, float]] = []
    for x in np.linspace(-45.0, 45.0, 10):
        for y in np.linspace(-12.0, 12.0, 8):
            world_points.append((float(x), float(y), 0.0, 16.0))
    for x in np.linspace(-60.0, 60.0, 48):
        for y in (-5.5, 5.5):
            world_points.append((float(x), y, 0.65, 22.0))

    points: list[RadarPoint] = []
    for x, y, z, snr in world_points:
        world = np.array((x, y, z), dtype=np.float64)
        sensor = rotation.T @ (world - translation)
        noisy = sensor + np.array(
            (
                random.gauss(0.0, 0.012),
                random.gauss(0.0, 0.012),
                random.gauss(0.0, 0.012),
            )
        )
        points.append(
            RadarPoint.from_cartesian(
                float(noisy[0]),
                float(noisy[1]),
                float(noisy[2]),
                random.gauss(0.0, 0.02),
                8.0,
                snr + random.gauss(0.0, 0.3),
            )
        )
    return tuple(points)
