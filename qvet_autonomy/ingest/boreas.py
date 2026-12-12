"""Boreas Navtech radar and Applanix trajectory ingestion.

The University of Toronto Institute for Aerospace Studies Boreas dataset is
licensed under CC BY 4.0. Classic Navtech polar radar frames contain calibrated
azimuth and reflectivity power, but no measured Doppler field. That missing
measurement is retained as ``None`` with zero confidence.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import struct
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.perception.radar_adapter import RadarFrameSI, RadarPointSI
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.replay.records import (
    DeviceConfigV1,
    ImuSampleV1,
    RadarObservationRecord,
)
from qvet_autonomy.replay.session_writer import SessionWriter

BOREAS_DATASET = "Boreas Autonomous Driving Dataset"
BOREAS_RT_DATASET = "Boreas-RT Autonomous Driving Dataset (independent DMU41)"
BOREAS_ATTRIBUTION = "Boreas Autonomous Driving Dataset"
BOREAS_LICENSE = "CC BY 4.0"
BOREAS_SOURCE_URL = "https://www.boreas.utias.utoronto.ca/"
NAVTECH_ENCODER_SIZE = 5_600
NAVTECH_UPGRADE_TIMESTAMP_US = 1_632_182_400_000_000
NAVTECH_OLD_RESOLUTION_M = 0.0596
NAVTECH_NEW_RESOLUTION_M = 0.04381
RADAR_SENSOR_ID = "BOREAS-NAVTECH-RADAR"
LIDAR_SENSOR_ID = "BOREAS-VELODYNE-LIDAR"


@dataclass(frozen=True, slots=True)
class BoreasRadarDetection:
    range_m: float
    azimuth_rad: float
    elevation_rad: float
    radial_velocity_mps: float | None
    radial_velocity_confidence: float
    power_db: float
    confidence: float


@dataclass(frozen=True, slots=True)
class BoreasRadarScan:
    timestamp_us: int
    detections: tuple[BoreasRadarDetection, ...]


@dataclass(frozen=True, slots=True)
class BoreasIngestResult:
    output_path: Path
    session_id: str
    source_license: str
    source_attribution: str
    radar_frames: int
    radar_detections: int
    pose_samples: int
    imu_samples: int


@dataclass(frozen=True, slots=True)
class _TimedRecord:
    timestamp_ns: int
    priority: int
    topic: str
    payload: object


def decode_boreas_radar_png(
    path: str | Path,
    *,
    power_threshold: float = 0.35,
    max_detections: int = 4_096,
) -> BoreasRadarScan:
    """Decode a classic Boreas Navtech polar scan without OpenCV."""

    if not 0.0 <= power_threshold <= 1.0:
        raise ValueError("power_threshold must be within [0, 1]")
    if max_detections <= 0:
        raise ValueError("max_detections must be positive")
    source = Path(path)
    rows = _decode_grayscale_png(source.read_bytes())
    timestamp_us = _timestamp_from_name(source)
    resolution_m = (
        NAVTECH_NEW_RESOLUTION_M
        if timestamp_us > NAVTECH_UPGRADE_TIMESTAMP_US
        else NAVTECH_OLD_RESOLUTION_M
    )
    minimum_power = round(power_threshold * 255.0)
    candidates: list[tuple[int, BoreasRadarDetection]] = []
    for row in rows:
        if len(row) < 12:
            raise ValueError(f"Boreas radar row in {source} is shorter than 12 bytes")
        row_timestamp_us = int.from_bytes(row[:8], "little", signed=False)
        if row_timestamp_us > 0:
            timestamp_us = min(timestamp_us, row_timestamp_us)
        encoder = int.from_bytes(row[8:10], "little", signed=False)
        azimuth_rad = encoder * 2.0 * math.pi / NAVTECH_ENCODER_SIZE
        powers = row[11:]
        for bin_index, power in enumerate(powers):
            if power < minimum_power:
                continue
            range_m = (bin_index + 0.5) * resolution_m
            candidates.append(
                (
                    power,
                    BoreasRadarDetection(
                        range_m=range_m,
                        azimuth_rad=azimuth_rad,
                        elevation_rad=0.0,
                        radial_velocity_mps=None,
                        radial_velocity_confidence=0.0,
                        power_db=20.0 * math.log10(float(power)),
                        confidence=power / 255.0,
                    ),
                )
            )
    selected = sorted(
        candidates,
        key=lambda item: (-item[0], item[1].azimuth_rad, item[1].range_m),
    )[:max_detections]
    detections = tuple(
        item[1]
        for item in sorted(
            selected, key=lambda item: (item[1].azimuth_rad, item[1].range_m)
        )
    )
    return BoreasRadarScan(timestamp_us=timestamp_us, detections=detections)


def ingest_boreas_session(
    input_directory: str | Path,
    output_path: str | Path,
    *,
    power_threshold: float = 0.35,
    max_detections_per_frame: int = 4_096,
    lidar_paths: tuple[Path, ...] = (),
    rt_imu_csv: Path | None = None,
    rt_range_offset_m: float | None = None,
) -> BoreasIngestResult:
    """Convert one Boreas sequence directory into a canonical QVET MCAP session."""

    root = Path(input_directory)
    radar_directory = root / "radar"
    applanix_directory = root / "applanix"
    radar_paths = tuple(
        sorted((*radar_directory.glob("*.png"), *radar_directory.glob("*.csv")))
    )
    if not radar_paths:
        raise ValueError("Boreas input must contain radar PNG or point CSV frames")
    if (rt_imu_csv is None) != (rt_range_offset_m is None):
        raise ValueError(
            "Boreas-RT needs both independent IMU and calibrated radar range offset"
        )
    rt_bytes = None
    if rt_imu_csv is not None:
        if (
            len(radar_paths) > 16
            or not lidar_paths
            or any(p.suffix != ".png" for p in radar_paths)
        ):
            raise ValueError(
                "Boreas-RT requires bounded paired polar PNG and LiDAR input"
            )
        with rt_imu_csv.open("rb") as stream:
            rt_bytes = stream.read(28_000_001)
        if not 0 < len(rt_bytes) <= 28_000_000:
            raise ValueError("raw DMU41 exceeds the byte limit")
    source_files = radar_paths + tuple(
        path
        for path in (
            applanix_directory / "gps_post_process.csv",
            applanix_directory / "radar_poses.csv",
            applanix_directory / "imu.csv",
        )
        if path.exists() and (rt_bytes is None or path.name != "imu.csv")
    )
    content_digest = _source_digest(root, source_files)
    if rt_bytes is not None and rt_range_offset_m is not None:
        content_digest = hashlib.sha256(
            b"qvet.boreas.rt/1\x00"
            + bytes.fromhex(content_digest)
            + struct.pack("<d", rt_range_offset_m)
            + hashlib.sha256(rt_bytes).digest()
        ).hexdigest()
    lidar_blobs: list[tuple[int, bytes]] = []
    if lidar_paths:
        if len(lidar_paths) > 16:
            raise ValueError("Boreas research import accepts at most 16 LiDAR sweeps")
        source = hashlib.sha256(
            b"qvet.boreas.multisensor/1\x00" + bytes.fromhex(content_digest)
        )
        stamps: set[int] = set()
        for path in sorted(lidar_paths, key=_timestamp_from_name):
            stamp = _timestamp_from_name(path)
            if stamp in stamps or path.suffix != ".bin" or path.is_symlink():
                raise ValueError("invalid or duplicate Boreas LiDAR object")
            with path.open("rb") as stream:
                raw = stream.read(6 * 1024**2 + 1)
            if not raw or len(raw) > 6 * 1024**2:
                raise ValueError("Boreas LiDAR sweep exceeds the byte limit")
            stamps.add(stamp)
            source.update(stamp.to_bytes(8, "big"))
            source.update(hashlib.sha256(raw).digest())
            lidar_blobs.append((stamp, raw))
        content_digest = source.hexdigest()
    session_id = f"boreas-{content_digest[:16]}"
    sensor_config_hash = f"sha256:{content_digest}"
    scans = tuple(
        _read_rt_scan(path, rt_range_offset_m, max_detections_per_frame)
        if rt_range_offset_m is not None
        else _read_radar_scan(
            path,
            power_threshold=power_threshold,
            max_detections=max_detections_per_frame,
        )
        for path in radar_paths
    )
    scan_from_ns = min(scan.timestamp_us for scan in scans) * 1_000
    scan_to_ns = max(scan.timestamp_us for scan in scans) * 1_000
    poses = _read_poses(
        applanix_directory,
        session_id=session_id,
        from_ns=scan_from_ns,
        to_ns=scan_to_ns,
    )
    imu_samples = (
        _read_dmu(rt_bytes, session_id, scan_from_ns, scan_to_ns)
        if rt_bytes is not None
        else _read_imu(
            applanix_directory / "imu.csv",
            session_id=session_id,
            from_ns=scan_from_ns,
            to_ns=scan_to_ns,
        )
    )
    records: list[_TimedRecord] = []
    config = DeviceConfigV1(
        session_id=session_id,
        configured_at_ns=0,
        sensor_config_hash=sensor_config_hash,
        firmware_version="boreas-bridge/1.0.0",
        capture_profile="RAW_BENCH",
        radar_frequency_band_ghz="76-81",
        source_dataset=BOREAS_RT_DATASET if rt_bytes is not None else BOREAS_DATASET,
        source_license=BOREAS_LICENSE,
        source_attribution="Boreas-RT, University of Toronto ASRL"
        if rt_bytes is not None
        else BOREAS_ATTRIBUTION,
        source_url=BOREAS_SOURCE_URL,
    )
    first_ns = (
        min(
            scan_from_ns,
            *(pose.utc_ns for pose in poses if pose.utc_ns is not None),
            *(sample.utc_ns for sample in imu_samples if sample.utc_ns is not None),
        )
        if (poses or imu_samples)
        else scan_from_ns
    )
    records.append(_TimedRecord(first_ns, 0, "/qvet/device_config", config))
    for pose in poses:
        assert pose.utc_ns is not None
        records.append(_TimedRecord(pose.utc_ns, 1, "/qvet/gnss", pose))
    for sample in imu_samples:
        assert sample.utc_ns is not None
        records.append(_TimedRecord(sample.utc_ns, 2, "/qvet/imu", sample))
    for frame_seq, scan in enumerate(scans):
        timestamp_ns = scan.timestamp_us * 1_000
        points = tuple(_to_radar_point(detection) for detection in scan.detections)
        frame = RadarFrameSI(
            sensor_id=RADAR_SENSOR_ID,
            frame_seq=frame_seq,
            sensor_time_ns=timestamp_ns - scan_from_ns,
            coordinate_frame="radar_sensor",
            frequency_band_ghz="76-81",
            points=points,
            confidence=(
                sum(point.confidence for point in points) / len(points)
                if points
                else 0.0
            ),
        )
        observation = MobileObservationV1(
            session_id=session_id,
            observation_id=f"boreas-radar-observation-{frame_seq:06d}",
            time_ns=timestamp_ns,
            pose_ref=(_nearest_pose_reference(poses, timestamp_ns) if poses else None),
            pose_confidence=0.95 if poses else 0.0,
            sensor_id=RADAR_SENSOR_ID,
            coordinate_frame="radar_sensor",
            radar_frame_ref=f"boreas-radar-frame-{frame_seq:06d}",
            radar_confidence=frame.confidence,
            clock_confidence=0.99,
            quality_confidence=frame.confidence,
        )
        records.append(
            _TimedRecord(
                timestamp_ns,
                3,
                "/qvet/radar",
                RadarObservationRecord(observation, frame),
            )
        )
    if lidar_blobs:
        for index, (stamp_us, raw) in enumerate(lidar_blobs):
            timestamp_ns = stamp_us * 1000
            if not scan_from_ns + 150_000_000 <= timestamp_ns <= scan_to_ns:
                raise ValueError("LiDAR sweep is outside the radar capture window")
            frame = _lidar_frame(session_id, index, stamp_us, raw)
            records.append(_TimedRecord(timestamp_ns, 4, "/qvet/lidar", frame))
    output = Path(output_path)
    with SessionWriter(output) as writer:
        for record in sorted(
            records, key=lambda item: (item.timestamp_ns, item.priority)
        ):
            _write_record(writer, record)
    return BoreasIngestResult(
        output_path=output,
        session_id=session_id,
        source_license=BOREAS_LICENSE,
        source_attribution=BOREAS_ATTRIBUTION,
        radar_frames=len(scans),
        radar_detections=sum(len(scan.detections) for scan in scans),
        pose_samples=len(poses),
        imu_samples=len(imu_samples),
    )


def _read_rt_scan(path: Path, offset: float, limit: int) -> BoreasRadarScan:
    import numpy as np

    from qvet_autonomy.ingest.boreas_rt import decode_rt_radar

    with path.open("rb") as stream:
        raw = stream.read(4 * 1024**2 + 1)
    scan = decode_rt_radar(raw, _timestamp_from_name(path), range_offset_m=offset)
    selected = np.sort(
        np.argsort(-scan.power_u8.astype(np.int16), kind="stable")[:limit]
    )
    # Use the last beam as the scan's availability time. Chirp flags are not Doppler.
    detections = tuple(
        BoreasRadarDetection(
            math.hypot(x, y),
            math.atan2(y, x),
            0.0,
            None,
            0.0,
            20.0 * math.log10(float(power) / 255),
            float(power) / 255,
        )
        for (x, y, _), power in zip(
            scan.xyz_m[selected], scan.power_u8[selected], strict=True
        )
    )
    return BoreasRadarScan(scan.scan_end_ns // 1000, detections)


def _read_dmu(
    raw: bytes, session: str, start: int, end: int
) -> tuple[ImuSampleV1, ...]:
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if rows.fieldnames != ["time", "wx", "wy", "wz", "ax", "ay", "az"]:
        raise ValueError("unexpected DMU41 CSV columns")
    result: list[ImuSampleV1] = []
    previous = -1
    lower = start - 90_000_000
    for row in rows:
        stamp = int(row["time"])
        if stamp <= previous:
            raise ValueError("unordered or duplicate DMU41 time")
        previous = stamp
        if stamp < lower:
            continue
        if stamp > end:
            break
        result.append(
            ImuSampleV1(
                session_id=session,
                seq=len(result),
                device_monotonic_ns=stamp - lower,
                utc_ns=stamp,
                coordinate_frame="device_body",
                acceleration_mps2=(
                    _csv_float(row, "ax"),
                    _csv_float(row, "ay"),
                    _csv_float(row, "az"),
                ),
                acceleration_confidence=1.0,
                angular_velocity_rps=(
                    _csv_float(row, "wx"),
                    _csv_float(row, "wy"),
                    _csv_float(row, "wz"),
                ),
                angular_velocity_confidence=1.0,
            )
        )
    if not result:
        raise ValueError("raw DMU41 does not overlap the capture")
    return tuple(result)


def _lidar_frame(
    session_id: str, index: int, stamp_us: int, raw: bytes
) -> dict[str, JsonValue]:
    # Radar-only imports do not need the optional recorded-data environment.
    from qvet_autonomy.ingest.boreas_lidar import decode_sweep

    sweep = decode_sweep(raw, stamp_us)
    points: list[JsonValue] = []
    stride = max(1, (len(sweep.xyz_m) + 1023) // 1024)
    for point, offset in zip(
        sweep.xyz_m[::stride], sweep.relative_seconds[::stride], strict=True
    ):
        if -0.15 <= offset <= 0 and all(abs(value) <= 500 for value in point):
            points.append(
                {
                    "offset_ns": round(float(offset) * 1e9),
                    "xyz_mm": [round(float(value) * 1000) for value in point],
                }
            )
    return {
        "schema": "qvet.lidar_frame/1",
        "session_id": session_id,
        "sensor_id": LIDAR_SENSOR_ID,
        "frame_seq": index,
        "utc_ns": sweep.timestamp_ns,
        "clock_uncertainty_ns": None,
        "coordinate_frame": "lidar_sensor",
        "points": points,
    }


def _read_radar_scan(
    path: Path, *, power_threshold: float, max_detections: int
) -> BoreasRadarScan:
    if path.suffix.lower() == ".png":
        return decode_boreas_radar_png(
            path,
            power_threshold=power_threshold,
            max_detections=max_detections,
        )
    detections: list[BoreasRadarDetection] = []
    with path.open("r", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            range_m = _csv_float(row, "range_m")
            azimuth_rad = _csv_float(row, "azimuth_rad")
            elevation_rad = _csv_float(row, "elevation_rad")
            doppler = _csv_optional_float(row, "doppler_velocity_mps")
            power_db = _csv_float(row, "power_db")
            detections.append(
                BoreasRadarDetection(
                    range_m=range_m,
                    azimuth_rad=azimuth_rad,
                    elevation_rad=elevation_rad,
                    radial_velocity_mps=doppler,
                    radial_velocity_confidence=1.0 if doppler is not None else 0.0,
                    power_db=power_db,
                    confidence=1.0,
                )
            )
    return BoreasRadarScan(
        timestamp_us=_timestamp_from_name(path),
        detections=tuple(detections[:max_detections]),
    )


def _to_radar_point(detection: BoreasRadarDetection) -> RadarPointSI:
    planar_range = detection.range_m * math.cos(detection.elevation_rad)
    return RadarPointSI(
        x_m=_canonical_float(planar_range * math.cos(detection.azimuth_rad)),
        y_m=_canonical_float(planar_range * math.sin(detection.azimuth_rad)),
        z_m=_canonical_float(detection.range_m * math.sin(detection.elevation_rad)),
        radial_velocity_mps=detection.radial_velocity_mps,
        radial_velocity_confidence=detection.radial_velocity_confidence,
        rcs_dbsm=None,
        snr_db=None,
        power_db=detection.power_db,
        confidence=detection.confidence,
    )


def _read_poses(
    directory: Path,
    *,
    session_id: str,
    from_ns: int,
    to_ns: int,
) -> tuple[MobilePoseV1, ...]:
    path = directory / "gps_post_process.csv"
    if not path.exists():
        return ()
    rows = tuple(_rows_in_window(path, from_ns=from_ns, to_ns=to_ns))
    poses: list[MobilePoseV1] = []
    for seq, (timestamp_ns, row) in enumerate(rows):
        latitude = _coordinate_degrees(_csv_float(row, "latitude"), latitude=True)
        longitude = _coordinate_degrees(_csv_float(row, "longitude"), latitude=False)
        roll = _csv_float(row, "roll")
        pitch = _csv_float(row, "pitch")
        yaw = _csv_float(row, "heading")
        poses.append(
            MobilePoseV1(
                session_id=session_id,
                seq=seq,
                device_monotonic_ns=max(0, timestamp_ns - from_ns),
                utc_ns=timestamp_ns,
                utc_uncertainty_ns=5_000_000,
                utc_confidence=0.95,
                lat_deg=latitude,
                lon_deg=longitude,
                alt_m=_csv_float(row, "altitude"),
                position_confidence=0.95,
                orientation_enu_xyzw=_quaternion_xyzw(roll, pitch, yaw),
                orientation_confidence=0.95,
                velocity_enu_mps=(
                    _csv_float(row, "vel_east"),
                    _csv_float(row, "vel_north"),
                    _csv_float(row, "vel_up"),
                ),
                velocity_confidence=0.95,
                position_covariance_m2=None,
                orientation_covariance_rad2=None,
                source="boreas-applanix-gps-post-process",
            )
        )
    return tuple(poses)


def _read_imu(
    path: Path,
    *,
    session_id: str,
    from_ns: int,
    to_ns: int,
) -> tuple[ImuSampleV1, ...]:
    if not path.exists():
        return ()
    samples: list[ImuSampleV1] = []
    for seq, (timestamp_ns, row) in enumerate(
        _rows_in_window(path, from_ns=from_ns, to_ns=to_ns)
    ):
        samples.append(
            ImuSampleV1(
                session_id=session_id,
                seq=seq,
                device_monotonic_ns=max(0, timestamp_ns - from_ns),
                utc_ns=timestamp_ns,
                coordinate_frame="device_body",
                acceleration_mps2=(
                    _csv_float(row, "accelx"),
                    _csv_float(row, "accely"),
                    _csv_float(row, "accelz"),
                ),
                acceleration_confidence=0.95,
                angular_velocity_rps=(
                    _csv_float(row, "angvel_x"),
                    _csv_float(row, "angvel_y"),
                    _csv_float(row, "angvel_z"),
                ),
                angular_velocity_confidence=0.95,
            )
        )
    return tuple(samples)


def _rows_in_window(
    path: Path, *, from_ns: int, to_ns: int
) -> Iterable[tuple[int, Mapping[str, str]]]:
    margin_ns = 100_000_000
    with path.open("r", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            try:
                timestamp_ns = round(float(row["GPSTime"]) * 1_000_000_000)
            except (KeyError, TypeError, ValueError):
                continue
            if timestamp_ns < from_ns - margin_ns:
                continue
            if timestamp_ns > to_ns + margin_ns:
                break
            yield timestamp_ns, row


def _decode_grayscale_png(data: bytes) -> tuple[bytes, ...]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Boreas radar frame is not a PNG file")
    width = 0
    height = 0
    compressed = bytearray()
    offset = 8
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        chunk_type = data[offset + 4 : offset + 8]
        payload_start = offset + 8
        payload_end = payload_start + length
        crc_end = payload_end + 4
        if crc_end > len(data):
            raise ValueError("Boreas radar PNG contains a truncated chunk")
        expected_crc = int.from_bytes(data[payload_end:crc_end], "big")
        actual_crc = (
            zlib.crc32(chunk_type + data[payload_start:payload_end]) & 0xFFFFFFFF
        )
        if expected_crc != actual_crc:
            raise ValueError("Boreas radar PNG failed CRC validation")
        payload = data[payload_start:payload_end]
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, compression, filtering, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
            if (bit_depth, color_type, compression, filtering, interlace) != (
                8,
                0,
                0,
                0,
                0,
            ):
                raise ValueError(
                    "Boreas radar PNG must be non-interlaced 8-bit grayscale"
                )
        elif chunk_type == b"IDAT":
            compressed.extend(payload)
        elif chunk_type == b"IEND":
            break
        offset = crc_end
    if width == 0 or height == 0:
        raise ValueError("Boreas radar PNG is missing an IHDR chunk")
    expected_size = height * (width + 1)
    if expected_size > 8 * 1024**2:
        raise ValueError("Boreas radar PNG exceeds the decoded scan limit")
    try:
        inflater = zlib.decompressobj()
        raw = inflater.decompress(bytes(compressed), expected_size + 1)
    except zlib.error as exc:
        raise ValueError("Boreas radar PNG compressed payload is invalid") from exc
    if len(raw) != expected_size or not inflater.eof or inflater.unused_data:
        raise ValueError("Boreas radar PNG scanline size is invalid")
    rows: list[bytes] = []
    previous = bytes(width)
    for row_index in range(height):
        start = row_index * (width + 1)
        filter_type = raw[start]
        filtered = raw[start + 1 : start + 1 + width]
        reconstructed = _unfilter_scanline(filter_type, filtered, previous)
        rows.append(reconstructed)
        previous = reconstructed
    return tuple(rows)


def _unfilter_scanline(filter_type: int, row: bytes, previous: bytes) -> bytes:
    result = bytearray(len(row))
    for index, value in enumerate(row):
        left = result[index - 1] if index > 0 else 0
        above = previous[index]
        upper_left = previous[index - 1] if index > 0 else 0
        if filter_type == 0:
            predictor = 0
        elif filter_type == 1:
            predictor = left
        elif filter_type == 2:
            predictor = above
        elif filter_type == 3:
            predictor = (left + above) // 2
        elif filter_type == 4:
            predictor = _paeth(left, above, upper_left)
        else:
            raise ValueError(f"Boreas radar PNG uses unknown filter {filter_type}")
        result[index] = (value + predictor) & 0xFF
    return bytes(result)


def _paeth(left: int, above: int, upper_left: int) -> int:
    estimate = left + above - upper_left
    distances = (
        (abs(estimate - left), left),
        (abs(estimate - above), above),
        (abs(estimate - upper_left), upper_left),
    )
    return min(distances, key=lambda item: item[0])[1]


def _source_digest(root: Path, paths: tuple[Path, ...]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        with path.open("rb") as stream:
            while block := stream.read(1024 * 1024):
                digest.update(block)
    return digest.hexdigest()


def _timestamp_from_name(path: Path) -> int:
    try:
        timestamp_us = int(path.stem)
    except ValueError as exc:
        raise ValueError(
            f"Boreas radar frame name must be a microsecond timestamp: {path.name}"
        ) from exc
    if timestamp_us < 0:
        raise ValueError("Boreas radar timestamp must be non-negative")
    return timestamp_us


def _csv_float(row: Mapping[str, str], key: str) -> float:
    try:
        value = float(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Boreas CSV field {key} must be numeric") from exc
    if not math.isfinite(value):
        raise ValueError(f"Boreas CSV field {key} must be finite")
    return _canonical_float(value)


def _csv_optional_float(row: Mapping[str, str], key: str) -> float | None:
    raw = row.get(key)
    if raw is None or not raw.strip():
        return None
    return _csv_float(row, key)


def _coordinate_degrees(value: float, *, latitude: bool) -> float:
    boundary = math.pi / 2.0 if latitude else math.pi
    converted = math.degrees(value) if abs(value) <= boundary else value
    valid_boundary = 90.0 if latitude else 180.0
    if not -valid_boundary <= converted <= valid_boundary:
        raise ValueError("Boreas WGS84 coordinate is outside its valid range")
    return converted


def _quaternion_xyzw(
    roll_rad: float, pitch_rad: float, yaw_rad: float
) -> tuple[float, float, float, float]:
    cr = math.cos(roll_rad / 2.0)
    sr = math.sin(roll_rad / 2.0)
    cp = math.cos(pitch_rad / 2.0)
    sp = math.sin(pitch_rad / 2.0)
    cy = math.cos(yaw_rad / 2.0)
    sy = math.sin(yaw_rad / 2.0)
    return tuple(
        _canonical_float(value)
        for value in (
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
            cr * cp * cy + sr * sp * sy,
        )
    )


def _canonical_float(value: float) -> float:
    return 0.0 if abs(value) < 1e-6 else value


def _nearest_pose_reference(poses: tuple[MobilePoseV1, ...], timestamp_ns: int) -> str:
    pose = min(
        poses,
        key=lambda candidate: abs((candidate.utc_ns or timestamp_ns) - timestamp_ns),
    )
    return f"boreas-pose-{pose.seq:06d}"


def _write_record(writer: SessionWriter, record: _TimedRecord) -> None:
    if isinstance(record.payload, DeviceConfigV1):
        writer.write_config(record.payload, log_time_ns=record.timestamp_ns)
    elif isinstance(record.payload, MobilePoseV1):
        writer.write_pose(record.payload, log_time_ns=record.timestamp_ns)
    elif isinstance(record.payload, ImuSampleV1):
        writer.write_imu(record.payload, log_time_ns=record.timestamp_ns)
    elif isinstance(record.payload, RadarObservationRecord):
        writer.write_radar(record.payload, log_time_ns=record.timestamp_ns)
    elif record.topic == "/qvet/lidar" and isinstance(
        frame := normalize_json_value(record.payload), dict
    ):
        writer.write_lidar(frame)
    else:
        raise TypeError(
            f"unsupported Boreas record type: {type(record.payload).__name__}"
        )
