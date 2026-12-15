"""Offline straight-pass experiment. No target data enters MCAP projection."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from itertools import pairwise
from math import atan2, degrees, dist, hypot
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.ingest.capture_geometry import (
    pose_bracket,
    validate_capture_geometry,
)
from qvet_autonomy.localization.geo import wgs84_to_enu
from qvet_autonomy.localization.pose import interpolate_pose
from qvet_autonomy.perception.radar_adapter import RadarFrameSI
from qvet_autonomy.perception.static_landmarks import (
    Point3,
    RigidTransform,
    localize_radar_point,
)
from qvet_autonomy.replay.records import DeviceConfigV1, ImuSampleV1
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader

TOLERANCE = 0.30
CLOCK_NS = 5_000_000
_FRAME = TypeAdapter(RadarFrameSI)
_IMU = TypeAdapter(ImuSampleV1)


class Survey(BaseModel):
    """Externally trusted acquisition record. IDs alone never certify a mount."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, strict=True
    )
    source: Literal["fixture", "research"]
    capture_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    recording_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    config_hash: str
    independent_mount_record: str = Field(min_length=1)
    sensor: str
    radar_to_device: RigidTransform
    device_to_vehicle: RigidTransform
    measured_xyz_and_doppler: bool
    # Independent calibration check, including interpolation and radar clock.
    pose_bound_m: float = Field(ge=0)
    lever_bound_m: float = Field(ge=0)
    xyz_bound_m: float = Field(ge=0)
    angle_bound_rad: float = Field(ge=0)
    radar_time_bound_ns: int = Field(ge=0)


class Proof(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, strict=True
    )
    release_id: str
    version: int
    artifact_sha256: str
    features: tuple[int, int, int]
    reference: Point3
    before: Survey
    after: Survey


@dataclass(frozen=True)
class View:
    stamp: int
    origin: Point3
    points: tuple[Point3, ...]


@dataclass(frozen=True)
class Traverse:
    survey: Survey
    reference: Point3
    views: tuple[View, ...]
    signal_sha256: str
    fault: str | None
    max_clock_ns: int


def project(path: Path, survey: Survey, reference: Point3) -> Traverse:
    if (
        path.stat().st_size > 16 * 1024**2
        or sha256(path.read_bytes()).hexdigest() != survey.capture_sha256
    ):
        raise ValueError("capture size or commitment mismatch")
    events: list[SessionEvent] = []
    for event in SessionReader(path).iter_events():
        if len(events) >= 4096:
            raise ValueError("expected a short target traverse")
        events.append(event)
    (config,) = [
        DeviceConfigV1.from_dict(e.payload)
        for e in events
        if e.topic == "/qvet/device_config"
    ]
    if (
        config.capture_profile != "NORMAL"
        or config.sensor_config_hash != survey.config_hash
    ):
        raise ValueError("expected the calibrated NORMAL profile")
    poses = validate_capture_geometry(events, radar_sensor_id=survey.sensor)
    times = [t for t, _ in poses]
    epoch = times[0] - poses[0][1].device_monotonic_ns
    fault = None
    if (
        not survey.measured_xyz_and_doppler
        or survey.pose_bound_m > 0.04
        or survey.lever_bound_m > 0.01
        or survey.xyz_bound_m > 0.025
        or survey.angle_bound_rad > 0.002
    ):
        fault = "uncertified measurement or calibration"
    gnss_error = max(
        abs(t - p.device_monotonic_ns - epoch) + (p.utc_uncertainty_ns or 0)
        for t, p in poses
    )
    clock = 0
    if any(
        p.session_id != config.session_id
        or p.source != "gnss_imu_fusion"
        or not p.velocity_enu_mps
        or not p.velocity_confidence
        or hypot(*p.velocity_enu_mps) > 5
        or not p.orientation_confidence
        for _, p in poses
    ):
        fault = "unsupported pose or speed"
    imu_times: list[int] = []
    views: list[View] = []
    signal = sha256()
    lever = survey.device_to_vehicle.apply_point(
        survey.radar_to_device.translation_xyz_m
    )
    if hypot(*lever) > 2:
        fault = "lever outside trial"
    for event in events:
        t = event.log_time_ns
        if event.topic == "/qvet/imu":
            imu = _IMU.validate_python(event.payload)
            imu_times.append(t)
            if (
                imu.session_id != config.session_id
                or imu.utc_ns != t
                or not imu.angular_velocity_confidence
                or not imu.angular_velocity_rps
                or hypot(*imu.angular_velocity_rps) > 0.02
            ):
                fault = "unsupported IMU or turn"
            clock = max(clock, abs(t - imu.device_monotonic_ns - epoch))
        if event.topic != "/qvet/radar":
            continue
        frame = _FRAME.validate_python(event.payload["radar_frame"])
        obs = event.payload["observation"]
        if (
            not isinstance(obs, dict)
            or obs["session_id"] != config.session_id
            or not obs["clock_confidence"]
        ):
            raise ValueError("unlinked radar observation")
        # Ignore absolute timestamps, identifiers, return order and metadata.
        samples = sorted(
            canonical_json([p.x_m, p.y_m, p.z_m, p.radial_velocity_mps])
            for p in frame.points
        )
        signal.update(("[" + ",".join(samples) + "]").encode())
        clock = max(clock, abs(t - frame.sensor_time_ns - epoch))
        pose = interpolate_pose(tuple(poses[i][1] for i in pose_bracket(times, t)), t)
        position = wgs84_to_enu(pose.lat_deg, pose.lon_deg, pose.alt_m, *reference)
        origin = RigidTransform(position, pose.orientation_enu_xyzw).apply_point(lever)
        points = []
        for p in frame.points:
            xyz = (p.x_m, p.y_m, p.z_m)
            if (
                p.radial_velocity_mps is None
                or not p.radial_velocity_confidence
                or not p.confidence
                or not 3 <= hypot(*xyz) <= 16
            ):
                continue
            hit = localize_radar_point(
                point_radar_m=xyz,
                radial_velocity_mps=p.radial_velocity_mps,
                confidence=p.confidence,
                pose=pose,
                pose_position_enu_m=position,
                radar_to_device=survey.radar_to_device,
                device_to_vehicle=survey.device_to_vehicle,
            )
            if hit:
                points.append(hit.position_enu_m)
        views.append(View(t, origin, tuple(points)))
    if (
        not imu_times
        or imu_times[0] > views[0].stamp
        or imu_times[-1] < views[-1].stamp
        or any(not 0 < b - a <= 20_000_000 for a, b in pairwise(imu_times))
    ):
        fault = "missing synchronized IMU"
    clock += gnss_error + survey.radar_time_bound_ns
    if clock > CLOCK_NS:
        fault = "clock outside 5 ms"
    elif views[0].stamp - clock < times[0] or views[-1].stamp + clock > times[-1]:
        fault = "clock envelope outside pose support"
    return Traverse(survey, reference, tuple(views), signal.hexdigest(), fault, clock)


@dataclass(frozen=True)
class Support:
    frames: int
    span_m: float
    angle_deg: float
    worst_m: float
    ambiguous: bool
    center_bounds_m: tuple[float, ...]

    @property
    def adequate(self) -> bool:
        return (
            not self.ambiguous
            and self.frames >= 4
            and self.span_m >= 4
            and self.angle_deg >= 12
        )


def _support(pass_: Traverse, pins: tuple[Point3, ...]) -> Support:
    looks: list[Point3] = []
    bounds = [0.0] * len(pins)
    survey = pass_.survey
    lever = survey.device_to_vehicle.apply_point(
        survey.radar_to_device.translation_xyz_m
    )
    clock_s = pass_.max_clock_ns / 1e9
    worst = 0.0
    ambiguous = False
    for view in pass_.views:
        groups = [[p for p in view.points if dist(p, pin) <= TOLERANCE] for pin in pins]
        if any(len(g) > 1 for g in groups):
            ambiguous = True
        if not all(len(g) == 1 for g in groups):
            continue
        looks.append(view.origin)
        for i, (pin, (point,)) in enumerate(zip(pins, groups, strict=True)):
            # Triangle inequality. Common-mode uncertainty never shrinks with N.
            reach = dist(view.origin, point) + 2  # maximum lever arm
            radius = 0.04 + 0.01 + 0.025 + 0.002 * reach + 0.005 * (5 + 0.02 * reach)
            worst = max(worst, dist(pin, point) + radius)
            # Preserve systematic errors at full size for each correspondence.
            arm = dist(view.origin, point) + hypot(*lever) + survey.lever_bound_m
            bound = (
                dist(pin, point)
                + survey.pose_bound_m
                + survey.lever_bound_m
                + survey.xyz_bound_m
                + survey.angle_bound_rad * arm
                + clock_s * (5 + 0.02 * arm)
            )
            bounds[i] = max(bounds[i], bound)
    span = angle = 0.0
    if looks:
        span = dist(looks[0], looks[-1])
        x, y, _ = pins[0]
        a, b = looks[0][0] - x, looks[0][1] - y
        c, d = looks[-1][0] - x, looks[-1][1] - y
        angle = degrees(atan2(abs(a * d - b * c), a * c + b * d))
    return Support(len(looks), span, angle, worst, ambiguous, tuple(bounds))


@dataclass(frozen=True)
class Decision:
    reason: str
    nearest_m: float | None
    earlier: Support
    later: Support
    upper_m: float | None

    @property
    def paired_upper_m(self) -> float | None:
        if self.upper_m is None:
            return None
        return max(
            a + b
            for a, b in zip(
                self.earlier.center_bounds_m, self.later.center_bounds_m, strict=True
            )
        )

    @property
    def confirmed(self) -> bool:
        return self.reason == "confirmed"

    @property
    def baseline(self) -> bool:
        return self.nearest_m is not None and self.nearest_m <= TOLERANCE


def decide(before: Traverse, after: Traverse, pins: tuple[Point3, ...]) -> Decision:
    if (
        before.reference != after.reference
        or len(pins) != 3
        or any(
            dist(p, q) <= 2 * TOLERANCE for i, p in enumerate(pins) for q in pins[:i]
        )
    ):
        raise ValueError("expected three separated centers in one ENU frame")
    a, b = before.survey, after.survey
    old, new = _support(before, pins), _support(after, pins)
    blocked = before.fault or after.fault
    if a.source != b.source:
        raise ValueError("mixed acquisition classes")
    if (
        a.recording_sha256 == b.recording_sha256
        or before.signal_sha256 == after.signal_sha256
    ):
        blocked = "replayed radar samples"
    elif (
        a.independent_mount_record == b.independent_mount_record
        or dist(
            a.device_to_vehicle.apply_point(a.radar_to_device.translation_xyz_m),
            b.device_to_vehicle.apply_point(b.radar_to_device.translation_xyz_m),
        )
        < 0.10
    ):
        blocked = "no independent remount"
    elif before.views[-1].stamp + CLOCK_NS * 2 >= after.views[0].stamp:
        blocked = "overlapping acquisition"
    if blocked or not old.adequate or old.worst_m > TOLERANCE:
        return Decision(blocked or "unsupported pin", None, old, new, None)
    nearest = min(
        (dist(p, pins[0]) for v in after.views for p in v.points), default=None
    )
    if not new.adequate:
        return Decision(
            "ambiguous" if new.ambiguous else "insufficient simultaneous views",
            nearest,
            old,
            new,
            None,
        )
    upper = old.worst_m + new.worst_m
    return Decision(
        "confirmed" if upper <= TOLERANCE else "uncertainty exceeds tolerance",
        nearest,
        old,
        new,
        upper,
    )
