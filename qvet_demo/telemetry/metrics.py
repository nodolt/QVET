"""Metrics helpers for QVET demo runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass
class MetricsTracker:
    """Collects SUMO info dict snapshots and computes presentation metrics."""

    delta_time: int
    rows: list[dict[str, Any]] = field(default_factory=list)

    def record(self, info: dict[str, Any]) -> None:
        self.rows.append(dict(info))

    def build_summary(
        self,
        *,
        mode: str,
        scenario: str,
        sim_seconds: int,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.rows:
            summary = {
                "mode": mode,
                "scenario": scenario,
                "sim_seconds": sim_seconds,
                "decision_steps": 0,
                "total_waiting_time": 0.0,
                "avg_queue_length": 0.0,
                "throughput": 0,
                "avg_speed": 0.0,
                "avg_waiting_time": 0.0,
            }
        else:
            decision_steps = len(self.rows)
            total_waiting_time = float(sum(row.get("system_total_waiting_time", 0.0) for row in self.rows))
            avg_queue_length = float(
                sum(row.get("agents_total_stopped", 0.0) for row in self.rows) / decision_steps
            )
            avg_speed = float(sum(row.get("system_mean_speed", 0.0) for row in self.rows) / decision_steps)
            avg_waiting_time = float(
                sum(row.get("system_mean_waiting_time", 0.0) for row in self.rows) / decision_steps
            )
            throughput = int(self.rows[-1].get("system_total_arrived", 0))

            summary = {
                "mode": mode,
                "scenario": scenario,
                "sim_seconds": sim_seconds,
                "decision_steps": decision_steps,
                "total_waiting_time": round(total_waiting_time, 3),
                "avg_queue_length": round(avg_queue_length, 3),
                "throughput": throughput,
                "avg_speed": round(avg_speed, 4),
                "avg_waiting_time": round(avg_waiting_time, 3),
            }

        if extra:
            summary.update(extra)
        return summary

    def to_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows)


def save_summary_csv(path: Path, summary: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([summary]).to_csv(path, index=False)


def save_timeseries_csv(path: Path, tracker: MetricsTracker) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tracker.to_dataframe().to_csv(path, index=False)


def compare_summaries(fixed: dict[str, Any], adaptive: dict[str, Any]) -> dict[str, float]:
    """Return improvement percentages for dashboard / logs."""

    def delta_pct(lower_better: bool, base: float, val: float) -> float:
        if base == 0:
            return 0.0
        if lower_better:
            return ((base - val) / base) * 100.0
        return ((val - base) / base) * 100.0

    return {
        "waiting_time_delta_pct": delta_pct(
            True, float(fixed["total_waiting_time"]), float(adaptive["total_waiting_time"])
        ),
        "avg_queue_delta_pct": delta_pct(
            True, float(fixed["avg_queue_length"]), float(adaptive["avg_queue_length"])
        ),
        "throughput_delta_pct": delta_pct(
            False, float(fixed["throughput"]), float(adaptive["throughput"])
        ),
    }


def simulated_congestion_delta_pct(deltas: dict[str, float]) -> float:
    """Blend aligned with public benchmark copy: waiting time + queue pressure."""
    return (
        float(deltas.get("waiting_time_delta_pct", 0.0))
        + float(deltas.get("avg_queue_delta_pct", 0.0))
    ) / 2.0
