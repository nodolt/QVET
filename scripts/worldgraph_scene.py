"""Forward-only simulated NORMAL captures. No pin IDs or labels in the sensor stream."""

from __future__ import annotations

from pathlib import Path
from random import Random

from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.perception.radar_adapter import RadarFrameSI, RadarPointSI
from qvet_autonomy.replay.records import (
    DeviceConfigV1,
    ImuSampleV1,
    RadarObservationRecord,
)
from qvet_autonomy.replay.session_writer import SessionWriter
from qvet_autonomy.world.landmark_revision import NS
from scripts.worldgraph_capture import profile

START = 1_800_000_000 * NS
ORIGIN = (41.7151, 44.8271, 0.0)
Point = tuple[float, float]
PINS: tuple[Point, ...] = ((-2.0, 9.0), (0.6, 9.0), (8.0, 15.0), (16.0, 12.0))
MOVED: tuple[Point, ...] = ((-2.0, 10.0), (0.6, 9.0), (9.0, 15.0), (16.0, 12.0))
SCREEN: Point = (0.3, 4.5)


def generate(
    path: Path, rig: str, second: int, points: tuple[Point, ...], seed: int
) -> None:
    """Six scans from a parked rig with its own lever arm and range noise."""
    rng = Random(seed * 1000 + second)
    session = path.stem
    start = START + second * NS
    cal = profile(rig)
    tx, ty, tz = cal.radar_to_device.translation_xyz_m
    with SessionWriter(path) as writer:
        writer.write_config(
            DeviceConfigV1(
                session_id=session,
                configured_at_ns=NS,
                sensor_config_hash="sha256:" + cal.sha256,
                firmware_version="research-1",
                capture_profile="NORMAL",
                radar_frequency_band_ghz="76-81",
            ),
            log_time_ns=start,
        )
        for tick in range(8):
            delta = tick * 50_000_000
            t = start + delta
            mono = NS + delta
            writer.write_pose(
                MobilePoseV1(
                    session_id=session,
                    seq=tick,
                    device_monotonic_ns=mono,
                    utc_ns=t,
                    utc_uncertainty_ns=100_000,
                    utc_confidence=1.0,
                    lat_deg=ORIGIN[0],
                    lon_deg=ORIGIN[1],
                    alt_m=0.0,
                    position_confidence=1.0,
                    orientation_enu_xyzw=(0.0, 0.0, 0.0, 1.0),
                    orientation_confidence=1.0,
                    velocity_enu_mps=(0.0, 0.0, 0.0),
                    velocity_confidence=1.0,
                    position_covariance_m2=None,
                    orientation_covariance_rad2=None,
                    source="gnss_imu_fusion",
                ),
                log_time_ns=t,
            )
            writer.write_imu(
                ImuSampleV1(
                    session_id=session,
                    seq=tick,
                    device_monotonic_ns=mono,
                    utc_ns=t,
                    coordinate_frame="device_body",
                    acceleration_mps2=(0.0, 0.0, 9.80665),
                    acceleration_confidence=1.0,
                    angular_velocity_rps=(0.0, 0.0, 0.0),
                    angular_velocity_confidence=1.0,
                ),
                log_time_ns=t,
            )
            if tick in (0, 7):
                continue
            hits = [
                RadarPointSI(
                    x - tx + rng.uniform(-0.01, 0.01),
                    y - ty + rng.uniform(-0.01, 0.01),
                    1.0 - tz + rng.uniform(-0.01, 0.01),
                    rng.uniform(-0.02, 0.02),
                    None,
                    None,
                    1.0,
                )
                for x, y in points
            ]
            rng.shuffle(hits)
            obs = MobileObservationV1(
                session_id=session,
                observation_id=f"o{tick}",
                time_ns=t,
                pose_ref=f"p{tick}",
                pose_confidence=1.0,
                sensor_id=rig,
                coordinate_frame="radar_sensor",
                radar_frame_ref=f"f{tick}",
                radar_confidence=1.0,
                clock_confidence=1.0,
                quality_confidence=1.0,
            )
            radar = RadarFrameSI(
                rig, tick - 1, mono, "radar_sensor", "76-81", tuple(hits), 1.0
            )
            writer.write_radar(RadarObservationRecord(obs, radar), log_time_ns=t)
