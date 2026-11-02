"""Deterministic multimodal QVET Mobile drive fixture generation."""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from pathlib import Path

from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.perception.radar_adapter import (
    CartesianRadarDetection,
    QvetRadarAdapter,
)

from .records import (
    DeviceConfigV1,
    DeviceHealthV1,
    ImuSampleV1,
    RadarObservationRecord,
)
from .session_writer import SessionWriter

UTC_START_NS = 1_800_000_000_000_000_000
MONOTONIC_START_NS = 1_000_000_000
FIRMWARE_VERSION = "qvet-mobile-fixture/0.2.0"
RADAR_SENSOR_ID = "RADAR-MOBILE-FRONT"
BASE_LAT_DEG = 41.7151
BASE_LON_DEG = 44.8271
BASE_ALT_M = 480.0
STATIC_LANDMARKS_ENU_M = tuple(
    (lateral_m, forward_m, 0.4 + 0.05 * (index % 3))
    for index, (lateral_m, forward_m) in enumerate(
        (
            (-5.0, 15.0),
            (5.0, 15.0),
            (-5.0, 30.0),
            (5.0, 30.0),
            (-5.0, 45.0),
            (5.0, 45.0),
            (-5.0, 60.0),
            (5.0, 60.0),
            (-5.0, 75.0),
            (5.0, 75.0),
            (-5.0, 90.0),
            (5.0, 90.0),
        )
    )
)


@dataclass(frozen=True, slots=True)
class FixtureResult:
    output_path: Path
    session_id: str
    sensor_config_hash: str
    firmware_version: str
    duration_s: float
    total_messages: int
    radar_detections: int


@dataclass(frozen=True, slots=True)
class MotionState:
    speed_mps: float
    acceleration_mps2: float
    yaw_rad: float
    yaw_rate_rps: float
    east_m: float
    north_m: float


def generate_deterministic_fixture(
    output_path: str | Path,
    *,
    duration_s: float = 10.0,
    seed: int = 42,
    utc_start_ns: int = UTC_START_NS,
) -> FixtureResult:
    if not math.isfinite(duration_s) or not 0.1 <= duration_s <= 3_600.0:
        raise ValueError("duration_s must be within [0.1, 3600]")
    ticks = round(duration_s * 100.0)
    normalized_duration_s = ticks / 100.0
    if not 0 <= utc_start_ns <= 2**63 - 1 - ticks * 10_000_000:
        raise ValueError("fixture timestamps exceed the signed 64-bit range")
    identity_material = f"{seed}:{normalized_duration_s:.2f}"
    if utc_start_ns != UTC_START_NS:
        identity_material += f":{utc_start_ns}"
    identity = hashlib.sha256(identity_material.encode("ascii")).hexdigest()
    session_id = f"session-{identity[:16]}"
    sensor_config_hash = (
        "sha256:"
        + hashlib.sha256(
            b"qvet-mobile-normal:radar-20hz:gnss-10hz:imu-100hz:health-1hz"
        ).hexdigest()
    )
    generator = random.Random(seed)
    adapter = QvetRadarAdapter(sensor_id=RADAR_SENSOR_ID)
    total_messages = 0
    radar_detections = 0
    output = Path(output_path)

    with SessionWriter(output) as writer:
        config = DeviceConfigV1(
            session_id=session_id,
            configured_at_ns=MONOTONIC_START_NS,
            sensor_config_hash=sensor_config_hash,
            firmware_version=FIRMWARE_VERSION,
            capture_profile="NORMAL",
            radar_frequency_band_ghz="76-81",
        )
        writer.write_config(config, log_time_ns=utc_start_ns)
        total_messages += 1

        for tick in range(ticks + 1):
            elapsed_s = tick / 100.0
            motion = _motion_state(elapsed_s)
            device_time_ns = MONOTONIC_START_NS + tick * 10_000_000
            utc_ns = utc_start_ns + tick * 10_000_000

            if tick % 10 == 0:
                pose_seq = tick // 10
                pose = _pose_sample(
                    session_id=session_id,
                    seq=pose_seq,
                    device_time_ns=device_time_ns,
                    utc_ns=utc_ns,
                    east_m=motion.east_m,
                    north_m=motion.north_m,
                    motion=motion,
                )
                writer.write_pose(pose, log_time_ns=utc_ns)
                total_messages += 1

            imu = ImuSampleV1(
                session_id=session_id,
                seq=tick,
                device_monotonic_ns=device_time_ns,
                utc_ns=utc_ns,
                coordinate_frame="device_body",
                acceleration_mps2=(
                    round(motion.acceleration_mps2, 6),
                    round(motion.speed_mps * -motion.yaw_rate_rps, 6),
                    9.80665,
                ),
                acceleration_confidence=0.99,
                angular_velocity_rps=(
                    0.0,
                    0.0,
                    round(-motion.yaw_rate_rps, 6),
                ),
                angular_velocity_confidence=0.99,
            )
            writer.write_imu(imu, log_time_ns=utc_ns)
            total_messages += 1

            if tick % 5 == 0:
                radar_seq = tick // 5
                detections = _radar_detections(
                    generator=generator,
                    east_m=motion.east_m,
                    north_m=motion.north_m,
                    motion=motion,
                )
                frame = adapter.convert_cartesian(
                    sensor_time_ns=device_time_ns,
                    frame_seq=radar_seq,
                    detections=detections,
                )
                observation = MobileObservationV1(
                    session_id=session_id,
                    observation_id=f"radar-observation-{radar_seq:06d}",
                    time_ns=utc_ns,
                    pose_ref=f"pose-{tick // 10:06d}",
                    pose_confidence=0.98,
                    sensor_id=RADAR_SENSOR_ID,
                    coordinate_frame="radar_sensor",
                    radar_frame_ref=f"radar-frame-{radar_seq:06d}",
                    radar_confidence=frame.confidence,
                    clock_confidence=0.99,
                    quality_confidence=0.97,
                )
                writer.write_radar(
                    RadarObservationRecord(observation, frame),
                    log_time_ns=utc_ns,
                )
                total_messages += 1
                radar_detections += len(frame.points)

            if tick % 100 == 0:
                health_seq = tick // 100
                health = DeviceHealthV1(
                    session_id=session_id,
                    seq=health_seq,
                    device_monotonic_ns=device_time_ns,
                    battery_soc_pct=round(96.0 - elapsed_s * 0.002, 6),
                    battery_voltage_mv=12_540,
                    charging_active=False,
                    board_temp_c=42.0,
                    radar_temp_c=45.0,
                    spool_used_bytes=total_messages * 512,
                    spool_total_bytes=8_000_000_000,
                    unuploaded_chunks=1,
                    cellular_rsrp_dbm=-86,
                    network_rat="LTE-Cat4",
                    modem_connected=True,
                    radar_dropped_frames=0,
                    confidence=1.0,
                )
                writer.write_health(health, log_time_ns=utc_ns)
                total_messages += 1

    return FixtureResult(
        output_path=output,
        session_id=session_id,
        sensor_config_hash=sensor_config_hash,
        firmware_version=FIRMWARE_VERSION,
        duration_s=normalized_duration_s,
        total_messages=total_messages,
        radar_detections=radar_detections,
    )


def _motion_state(elapsed_s: float) -> MotionState:
    """Return the exact state of the canonical ten-second drive profile."""

    if not math.isfinite(elapsed_s):
        raise ValueError("elapsed_s must be finite")
    time_s = max(0.0, elapsed_s)
    if time_s <= 2.0:
        return MotionState(
            speed_mps=6.0 * time_s,
            acceleration_mps2=6.0,
            yaw_rad=0.0,
            yaw_rate_rps=0.0,
            east_m=0.0,
            north_m=3.0 * time_s * time_s,
        )
    if time_s < 5.5:
        return MotionState(
            speed_mps=12.0,
            acceleration_mps2=0.0,
            yaw_rad=0.0,
            yaw_rate_rps=0.0,
            east_m=0.0,
            north_m=12.0 + 12.0 * (time_s - 2.0),
        )
    if time_s <= 7.5:
        phase_s = time_s - 5.5
        return MotionState(
            speed_mps=12.0 - 6.0 * phase_s,
            acceleration_mps2=-6.0,
            yaw_rad=0.0,
            yaw_rate_rps=0.0,
            east_m=0.0,
            north_m=54.0 + 12.0 * phase_s - 3.0 * phase_s * phase_s,
        )
    if time_s < 8.5:
        return MotionState(0.0, 0.0, 0.0, 0.0, 0.0, 66.0)
    if time_s <= 10.0:
        phase_s = time_s - 8.5
        acceleration_mps2 = 8.0 / 3.0
        yaw_rate_rps = math.pi / 3.0
        yaw_rad = yaw_rate_rps * phase_s
        east_offset_m = acceleration_mps2 * (
            -phase_s * math.cos(yaw_rad) / yaw_rate_rps
            + math.sin(yaw_rad) / (yaw_rate_rps * yaw_rate_rps)
        )
        north_offset_m = acceleration_mps2 * (
            phase_s * math.sin(yaw_rad) / yaw_rate_rps
            + (math.cos(yaw_rad) - 1.0) / (yaw_rate_rps * yaw_rate_rps)
        )
        return MotionState(
            speed_mps=acceleration_mps2 * phase_s,
            acceleration_mps2=acceleration_mps2,
            yaw_rad=yaw_rad,
            yaw_rate_rps=yaw_rate_rps,
            east_m=east_offset_m,
            north_m=66.0 + north_offset_m,
        )
    turn_end = _motion_state(10.0)
    return MotionState(
        speed_mps=4.0,
        acceleration_mps2=0.0,
        yaw_rad=math.pi / 2.0,
        yaw_rate_rps=0.0,
        east_m=turn_end.east_m + 4.0 * (time_s - 10.0),
        north_m=turn_end.north_m,
    )


def _pose_sample(
    *,
    session_id: str,
    seq: int,
    device_time_ns: int,
    utc_ns: int,
    east_m: float,
    north_m: float,
    motion: MotionState,
) -> MobilePoseV1:
    latitude = BASE_LAT_DEG + north_m / 111_320.0
    longitude = BASE_LON_DEG + east_m / (
        111_320.0 * math.cos(math.radians(BASE_LAT_DEG))
    )
    velocity_east = motion.speed_mps * math.sin(motion.yaw_rad)
    velocity_north = motion.speed_mps * math.cos(motion.yaw_rad)
    return MobilePoseV1(
        session_id=session_id,
        seq=seq,
        device_monotonic_ns=device_time_ns,
        utc_ns=utc_ns,
        utc_uncertainty_ns=50,
        utc_confidence=0.99,
        lat_deg=round(latitude, 9),
        lon_deg=round(longitude, 9),
        alt_m=BASE_ALT_M,
        position_confidence=0.98,
        orientation_enu_xyzw=(
            0.0,
            0.0,
            round(math.sin(-motion.yaw_rad / 2.0), 9),
            round(math.cos(motion.yaw_rad / 2.0), 9),
        ),
        orientation_confidence=0.97,
        velocity_enu_mps=(
            round(velocity_east, 6),
            round(velocity_north, 6),
            0.0,
        ),
        velocity_confidence=0.96,
        position_covariance_m2=(0.04, 0.0, 0.0, 0.04, 0.0, 0.09),
        orientation_covariance_rad2=(
            0.0004,
            0.0,
            0.0,
            0.0004,
            0.0,
            0.0009,
        ),
        source="gnss_imu_fusion",
    )


def _radar_detections(
    *,
    generator: random.Random,
    east_m: float,
    north_m: float,
    motion: MotionState,
) -> tuple[CartesianRadarDetection, ...]:
    detections: list[CartesianRadarDetection] = []
    ego_velocity_enu = (
        motion.speed_mps * math.sin(motion.yaw_rad),
        motion.speed_mps * math.cos(motion.yaw_rad),
    )
    cos_yaw = math.cos(motion.yaw_rad)
    sin_yaw = math.sin(motion.yaw_rad)
    for index, landmark in enumerate(STATIC_LANDMARKS_ENU_M):
        delta_east_m = landmark[0] - east_m
        delta_north_m = landmark[1] - north_m
        lateral_m = cos_yaw * delta_east_m - sin_yaw * delta_north_m
        forward_m = sin_yaw * delta_east_m + cos_yaw * delta_north_m
        range_m = math.sqrt(
            delta_east_m * delta_east_m
            + delta_north_m * delta_north_m
            + landmark[2] * landmark[2]
        )
        if forward_m <= 1.0 or range_m > 90.0:
            continue
        radial_velocity_mps = (
            -(ego_velocity_enu[0] * delta_east_m + ego_velocity_enu[1] * delta_north_m)
            / range_m
        )
        detections.append(
            (
                round(lateral_m + generator.uniform(-0.03, 0.03), 6),
                round(forward_m + generator.uniform(-0.03, 0.03), 6),
                round(landmark[2], 6),
                round(radial_velocity_mps, 6),
                round(7.0 + index * 0.5, 6),
                round(22.0 - index * 0.4, 6),
            )
        )
    return tuple(detections)
