"""Decision engine replay  -  parse logs/CSV and produce operator-facing artifacts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from qvet_demo.config.settings import (
    DECISION_REPLAY_MD,
    DECISION_TIMELINE_CSV,
    OUTPUT_DIR,
    QVET_AI_DECISIONS,
    QVET_AI_METRICS,
    QVET_AI_STEPS,
    REPO_ROOT,
)

_DECISION_RE = re.compile(
    r"\[Decision\]\s+(\w+):\s+phase\s+(\d+)\s*->\s*(\d+)\s*\|\s*pressure=([\d.]+)\s*\((.+)\)\s*$"
)
_DELTA_TIME_SEC = 5


@dataclass
class DecisionRecord:
    replay_index: int
    intersection_id: str
    phase_from: int
    phase_to: int
    pressure: float
    reason: str
    phase_changed: bool
    control_step: int | None = None
    sim_time_sec: float | None = None
    network_queue: float | None = None
    network_throughput: float | None = None
    intersection_stopped: float | None = None
    interpretation: str = ""

    @property
    def decision_summary(self) -> str:
        if self.phase_changed:
            return f"Switch phase {self.phase_from} → {self.phase_to}"
        return f"Hold phase {self.phase_to}"


@dataclass
class ReplayBundle:
    decisions: list[DecisionRecord]
    metrics: dict[str, Any]
    steps: pd.DataFrame | None
    intersections: int
    missing: list[str] = field(default_factory=list)


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def parse_decision_log(text: str) -> list[DecisionRecord]:
    records: list[DecisionRecord] = []
    for idx, line in enumerate(line.strip() for line in text.splitlines() if line.strip()):
        match = _DECISION_RE.match(line)
        if not match:
            continue
        ts_id, p_from, p_to, pressure, reason = match.groups()
        p_from_i, p_to_i = int(p_from), int(p_to)
        records.append(
            DecisionRecord(
                replay_index=idx,
                intersection_id=ts_id,
                phase_from=p_from_i,
                phase_to=p_to_i,
                pressure=float(pressure),
                reason=reason.strip(),
                phase_changed=p_from_i != p_to_i,
            )
        )
    return records


def _infer_control_steps(records: list[DecisionRecord], intersections: int) -> None:
    if intersections <= 0 or not records:
        return
    for i, rec in enumerate(records):
        rec.control_step = i // intersections + 1
        rec.sim_time_sec = float(rec.control_step * _DELTA_TIME_SEC)


def _attach_step_context(records: list[DecisionRecord], steps: pd.DataFrame | None) -> None:
    if steps is None or steps.empty or not records:
        return
    steps = steps.sort_values("step")
    for rec in records:
        if rec.sim_time_sec is None:
            continue
        row = steps.iloc[(steps["step"] - rec.sim_time_sec).abs().argsort()[:1]]
        if row.empty:
            continue
        r = row.iloc[0]
        rec.network_queue = _float_or_none(r.get("agents_total_stopped"))
        rec.network_throughput = _float_or_none(r.get("system_total_arrived"))
        col = f"{rec.intersection_id}_stopped"
        if col in r.index:
            rec.intersection_stopped = _float_or_none(r[col])


def _float_or_none(val: Any) -> float | None:
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def _interpret(rec: DecisionRecord) -> str:
    if rec.phase_changed:
        base = (
            f"Intersection {rec.intersection_id} had the highest queue pressure "
            f"({rec.pressure:.3f}), so the engine extended green for phase {rec.phase_to} "
            f"to drain that approach."
        )
    else:
        base = (
            f"Intersection {rec.intersection_id} kept phase {rec.phase_to}  -  "
            f"pressure ({rec.pressure:.3f}) still favored the current movement."
        )
    if rec.network_queue is not None:
        base += f" Network queue at step: {int(rec.network_queue)} vehicles stopped."
    return base


def load_replay_bundle(
    *,
    decisions_path: Path = QVET_AI_DECISIONS,
    steps_path: Path = QVET_AI_STEPS,
    metrics_path: Path = QVET_AI_METRICS,
) -> ReplayBundle:
    missing: list[str] = []
    metrics: dict[str, Any] = {}
    if metrics_path.exists():
        df = pd.read_csv(metrics_path)
        if not df.empty:
            metrics = df.iloc[-1].to_dict()
    else:
        missing.append(_rel(metrics_path))

    steps: pd.DataFrame | None = None
    if steps_path.exists():
        steps = pd.read_csv(steps_path)
    else:
        missing.append(_rel(steps_path))

    if not decisions_path.exists():
        missing.append(_rel(decisions_path))
        return ReplayBundle(decisions=[], metrics=metrics, steps=steps, intersections=16, missing=missing)

    records = parse_decision_log(decisions_path.read_text(encoding="utf-8"))
    intersections = int(metrics.get("intersections", 16) or 16)
    _infer_control_steps(records, intersections)
    _attach_step_context(records, steps)
    for rec in records:
        rec.interpretation = _interpret(rec)
    return ReplayBundle(
        decisions=records,
        metrics=metrics,
        steps=steps,
        intersections=intersections,
        missing=missing,
    )


def select_representative(
    records: list[DecisionRecord],
    *,
    latest_n: int = 8,
    top_pressure_n: int = 5,
) -> list[DecisionRecord]:
    """Latest phase changes + highest-pressure events (deduplicated)."""
    seen: set[int] = set()
    picked: list[DecisionRecord] = []

    phase_changes = [r for r in records if r.phase_changed]
    for rec in phase_changes[-latest_n:]:
        if rec.replay_index not in seen:
            seen.add(rec.replay_index)
            picked.append(rec)

    by_pressure = sorted(records, key=lambda r: r.pressure, reverse=True)
    for rec in by_pressure[:top_pressure_n]:
        if rec.replay_index not in seen:
            seen.add(rec.replay_index)
            picked.append(rec)

    if not picked:
        picked = records[-latest_n:]
    return picked


def build_timeline_dataframe(records: list[DecisionRecord]) -> pd.DataFrame:
    rows = []
    for rec in records:
        rows.append(
            {
                "replay_index": rec.replay_index,
                "control_step": rec.control_step,
                "sim_time_sec": rec.sim_time_sec,
                "intersection_id": rec.intersection_id,
                "phase_from": rec.phase_from,
                "phase_to": rec.phase_to,
                "phase_changed": rec.phase_changed,
                "pressure": rec.pressure,
                "reason": rec.reason,
                "network_queue": rec.network_queue,
                "network_throughput": rec.network_throughput,
                "intersection_stopped": rec.intersection_stopped,
                "interpretation": rec.interpretation,
            }
        )
    return pd.DataFrame(rows)


def ai_explanation_block(metrics: dict[str, Any]) -> str:
    scenario = metrics.get("scenario", "simulation")
    intersections = int(metrics.get("intersections", 16) or 16)
    return f"""## AI decision explanation

**Traffic state → pressure score → phase selection → expected network effect**

1. **Traffic state**  -  Each intersection observation (queue length per approach) is normalized into a `TrafficState` every {_DELTA_TIME_SEC}s across **{intersections}** intersections in `{scenario}`.
2. **Pressure score**  -  The decision engine scores each candidate green phase by queue pressure. The highest score wins (logged as `pressure=…`).
3. **Phase selection**  -  When another phase has higher pressure, SUMO switches `phase A → phase B`. Otherwise the controller holds the current phase.
4. **Network effect**  -  Coordinated phase changes reduce network-wide stopped vehicles and waiting time versus fixed-time programs (see `outputs/qvet_ai_metrics.csv` vs fixed-time baseline).

This replay visualizes **what the engine chose and why**, using the saved decision log and simulation timeseries  -  no simulation logic is re-run.
"""


def build_replay_markdown(bundle: ReplayBundle, representative: list[DecisionRecord]) -> str:
    m = bundle.metrics
    lines = [
        "# QVET.AI Decision Engine Replay",
        "",
        "Technical replay of adaptive signal decisions from the last simulation run.",
        "",
        "## Run summary",
        "",
        f"| Field | Value |",
        f"|-------|-------|",
        f"| Scenario | {m.get('scenario', ' - ')} |",
        f"| Sim duration | {m.get('sim_seconds', ' - ')}s |",
        f"| Control steps | {m.get('control_steps', ' - ')} |",
        f"| Intersections | {m.get('intersections', ' - ')} |",
        f"| Total waiting time | {float(m.get('total_waiting_time', 0)):,.1f} |",
        f"| Avg queue length | {float(m.get('avg_queue_length', 0)):,.2f} |",
        f"| Throughput (arrived) | {int(float(m.get('throughput', 0))):,} |",
        f"| Decisions in log | {len(bundle.decisions)} |",
        "",
        ai_explanation_block(m),
        "",
        "## Representative decisions",
        "",
    ]
    if not representative:
        lines.append("_No decisions parsed  -  run adaptive simulation first._")
    for rec in representative:
        lines.extend(
            [
                f"### Intersection {rec.intersection_id} @ ~{rec.sim_time_sec or '?'}s (step {rec.control_step or '?'})",
                "",
                f"- **Decision:** {rec.decision_summary}",
                f"- **Pressure:** {rec.pressure:.3f}",
                f"- **Reason:** {rec.reason}",
            ]
        )
        if rec.network_queue is not None:
            lines.append(f"- **Network queue:** {int(rec.network_queue)} stopped")
        if rec.network_throughput is not None:
            lines.append(f"- **Throughput so far:** {int(rec.network_throughput)} arrived")
        if rec.intersection_stopped is not None:
            lines.append(f"- **Approach queue:** {int(rec.intersection_stopped)} stopped")
        lines.append(f"- **Why it matters:** {rec.interpretation}")
        lines.append("")

    phase_changes = sum(1 for r in bundle.decisions if r.phase_changed)
    lines.extend(
        [
            "## Statistics",
            "",
            f"- Phase changes in replay sample: **{phase_changes}** / {len(bundle.decisions)}",
            f"- Peak pressure in sample: **{max((r.pressure for r in bundle.decisions), default=0):.3f}**",
            "",
            "## Artifacts",
            "",
            f"- Timeline CSV: `{_rel(DECISION_TIMELINE_CSV)}`",
            f"- Source log: `{_rel(QVET_AI_DECISIONS)}`",
            f"- Timeseries: `{_rel(QVET_AI_STEPS)}`",
            "",
        ]
    )
    return "\n".join(lines)


def write_replay_artifacts(
    bundle: ReplayBundle,
    *,
    md_path: Path = DECISION_REPLAY_MD,
    csv_path: Path = DECISION_TIMELINE_CSV,
) -> tuple[Path, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timeline = build_timeline_dataframe(bundle.decisions)
    timeline.to_csv(csv_path, index=False)
    rep = select_representative(bundle.decisions)
    md_path.write_text(build_replay_markdown(bundle, rep), encoding="utf-8")
    return md_path, csv_path


def run_decision_replay(*, latest_n: int = 8, top_pressure_n: int = 5) -> int:
    """Load artifacts, write outputs, return exit code."""
    bundle = load_replay_bundle()
    if bundle.missing and not bundle.decisions:
        return 1
    write_replay_artifacts(bundle)
    representative = select_representative(
        bundle.decisions, latest_n=latest_n, top_pressure_n=top_pressure_n
    )
    return 0 if bundle.decisions else 1
