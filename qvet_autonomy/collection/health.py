"""Rule-based diagnostics from authenticated capture telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import isfinite
from typing import Literal

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.replay.session_reader import SessionEvent

HEALTH_POLICY = "capture-health/1"
HEALTH_MAX_AGE_NS = 120_000_000_000
_NS = 1_000_000_000
Advice = Literal["SYNC", "PRIORITY_ONLY", "BUFFER", "HOLD"]


@dataclass(frozen=True, slots=True)
class HealthReport:
    observed_at_ns: int
    advice: Advice
    data: dict[str, JsonValue]


def _integer(payload: dict[str, JsonValue], field: str) -> int:
    value = payload[field]
    if type(value) is not int or value < 0:
        raise ValueError("invalid telemetry integer")
    return value


def _number(payload: dict[str, JsonValue], field: str) -> float:
    value = payload[field]
    if (
        not isinstance(value, (float, int))
        or isinstance(value, bool)
        or not isfinite(value)
    ):
        raise ValueError("invalid telemetry number")
    return float(value)


def _gap(timestamps: list[int]) -> int | None:
    return max((b - a for a, b in pairwise(timestamps)), default=None)


def analyze_health(
    events: list[SessionEvent], *, manifest_sha256: str, source: str, key_epoch: int
) -> HealthReport:
    reasons: list[JsonValue] = []
    health = [event for event in events if event.topic == "/qvet/device_health"]
    gnss = [event.log_time_ns for event in events if event.topic == "/qvet/gnss"]
    radar = [event.log_time_ns for event in events if event.topic == "/qvet/radar"]
    sample_time = health[-1].log_time_ns if health else events[-1].log_time_ns
    gnss_gap = _gap(gnss)
    radar_gap = _gap(radar)
    signals: dict[str, JsonValue] = {
        "gnss_samples": len(gnss),
        "radar_samples": len(radar),
        "max_gnss_gap_ms": None if gnss_gap is None else gnss_gap // 1_000_000,
        "max_radar_gap_ms": None if radar_gap is None else radar_gap // 1_000_000,
        "modem_connected": None,
        "spool_used_bps": None,
        "pending_chunks": None,
        "radar_dropped_frames_delta": None,
        "battery_pct": None,
        "board_temp_c": None,
        "radar_temp_c": None,
    }
    if len(health) < 2 or events[-1].log_time_ns - sample_time > 3 * _NS:
        reasons.append("INSUFFICIENT_HEALTH_HISTORY")
    if gnss_gap is None or gnss_gap > 250_000_000:
        reasons.append("GNSS_GAP")
    if radar_gap is None or radar_gap > 250_000_000:
        reasons.append("RADAR_GAP")
    if health:
        try:
            _read_samples(health, reasons, signals)
        except (KeyError, TypeError, ValueError, OverflowError):
            reasons.append("INVALID_HEALTH_SAMPLE")
    advice: Advice
    if any(
        reason in reasons
        for reason in (
            "INVALID_HEALTH_SAMPLE",
            "INSUFFICIENT_HEALTH_HISTORY",
            "HEALTH_CLOCK_INCONSISTENT",
            "HEALTH_SEQUENCE_GAP",
            "HEALTH_COUNTER_RESET",
        )
    ):
        advice = "HOLD"
    elif "MODEM_OFFLINE" in reasons:
        advice = "BUFFER"
    elif reasons:
        advice = "PRIORITY_ONLY"
    else:
        advice = "SYNC"
    return HealthReport(
        sample_time,
        advice,
        {
            "policy": HEALTH_POLICY,
            "source": source,
            "key_epoch": key_epoch,
            "capture_manifest_sha256": manifest_sha256,
            "observed_at_ns": str(sample_time),
            "sample_count": len(health),
            "reasons": reasons,
            "advice": advice,
            "signals": signals,
        },
    )


def _read_samples(
    health: list[SessionEvent], reasons: list[JsonValue], signals: dict[str, JsonValue]
) -> None:
    telemetry = [event.payload for event in health]
    clocks = [_integer(item, "device_monotonic_ns") for item in telemetry]
    sequence = [_integer(item, "seq") for item in telemetry]
    drops = [_integer(item, "radar_dropped_frames") for item in telemetry]
    if any(b != a + 1 for a, b in pairwise(sequence)):
        reasons.append("HEALTH_SEQUENCE_GAP")
    utc_steps = [b.log_time_ns - a.log_time_ns for a, b in pairwise(health)]
    clock_steps = [b - a for a, b in pairwise(clocks)]
    if any(
        utc <= 0 or step <= 0 or abs(utc - step) > 100_000_000 + utc // 200
        for utc, step in zip(utc_steps, clock_steps, strict=True)
    ):
        reasons.append("HEALTH_CLOCK_INCONSISTENT")
    if any(step > 3 * _NS for step in utc_steps):
        reasons.append("HEALTH_SAMPLE_GAP")
    if any(b < a for a, b in pairwise(drops)):
        reasons.append("HEALTH_COUNTER_RESET")
    elif len(drops) > 1:
        signals["radar_dropped_frames_delta"] = drops[-1] - drops[0]
        if drops[-1] > drops[0]:
            reasons.append("RADAR_DROPS_REPORTED")
    for sample in telemetry:
        used = _integer(sample, "spool_used_bytes")
        total = _integer(sample, "spool_total_bytes")
        if total == 0 or used > total:
            raise ValueError("invalid reported spool capacity")
    latest = telemetry[-1]
    modem = latest["modem_connected"]
    charging = latest["charging_active"]
    if not isinstance(modem, bool) or not isinstance(charging, bool):
        raise TypeError("invalid device state")
    battery = _number(latest, "battery_soc_pct")
    board = _number(latest, "board_temp_c")
    radar = _number(latest, "radar_temp_c")
    capacity = (
        _integer(latest, "spool_used_bytes")
        * 10_000
        // _integer(latest, "spool_total_bytes")
    )
    pending = _integer(latest, "unuploaded_chunks")
    signals.update(
        modem_connected=modem,
        spool_used_bps=capacity,
        pending_chunks=pending,
        battery_pct=battery,
        board_temp_c=board,
        radar_temp_c=radar,
    )
    if not modem:
        reasons.append("MODEM_OFFLINE")
    if capacity >= 8500:
        reasons.append("SPOOL_PRESSURE")
    if battery < 15 and not charging:
        reasons.append("LOW_BATTERY")
    if max(board, radar) >= 75:
        reasons.append("THERMAL_PRESSURE")
