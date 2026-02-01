"""Generate outputs/demo_report.md from latest demo artifacts."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from qvet_demo import __version__
from qvet_demo.config.camera_profile import CameraProfile, load_camera_profile
from qvet_demo.config.settings import (
    CALIBRATION_OVERLAY_JPG,
    CALIBRATION_REPORT_MD,
    CAMERA_ANNOTATED_MP4,
    CAMERA_COUNTS_CSV,
    DECISION_REPLAY_MD,
    DECISION_TIMELINE_CSV,
    DEMO_REPORT,
    FIXED_TIME_METRICS,
    FIXED_TIME_STEPS,
    QVET_AI_DECISIONS,
    QVET_AI_METRICS,
    QVET_AI_STEPS,
    REPO_ROOT,
)
from qvet_demo.telemetry.artifacts import ensure_output_dir, list_standard_artifacts
from qvet_demo.telemetry.metrics import compare_summaries

_DECISION_RE = re.compile(
    r"\[Decision\]\s+(\w+):\s+phase\s+(\d+)\s*->\s*(\d+)\s*\|\s*pressure=([\d.]+)\s*\((.+)\)\s*$"
)


def _rel(path: Path) -> str:
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _file_status(path: Path) -> str:
    if not path.exists():
        return "not generated"
    size = path.stat().st_size
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return f"available ({size:,} B, {mtime.strftime('%Y-%m-%d %H:%M UTC')})"


def _load_metrics_csv(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    return df.iloc[-1].to_dict()


def _load_camera_summary(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    last = df.iloc[-1]
    visible_col = "visible_vehicles_now" if "visible_vehicles_now" in df.columns else "vehicles"

    summary: dict[str, Any] = {
        "frames": int(len(df)),
        "duration_sec": float(last.get("timestamp_sec", 0.0)),
        "final_visible": int(last.get(visible_col, 0)),
        "total_crossed": int(last.get("total_crossed_all", last.get("total_crossed", 0))),
        "final_density": str(last.get("density_estimate", last.get("estimated_density", "unknown"))),
        "peak_visible": int(df[visible_col].max()),
        "avg_visible": round(float(df[visible_col].mean()), 2),
        "final_confirmed": int(last.get("confirmed_tracks", 0)),
        "avg_confirmed": round(float(df["confirmed_tracks"].mean()), 2)
        if "confirmed_tracks" in df.columns
        else None,
        "final_confidence": str(last.get("state_confidence", " - ")),
        "flow_by_line": {
            c.replace("crossed_", ""): int(last[c])
            for c in df.columns
            if c.startswith("crossed_") and c != "crossed_all"
        },
    }
    return summary


def _infer_camera_profile() -> CameraProfile | None:
    profiles_dir = REPO_ROOT / "qvet_demo" / "config" / "camera_profiles"
    if not profiles_dir.exists():
        return None
    candidates = sorted(profiles_dir.glob("*.yaml"))
    if not candidates:
        return None
    preferred = profiles_dir / "street.yaml"
    path = preferred if preferred.exists() else candidates[0]
    try:
        return load_camera_profile(path)
    except Exception:
        return None


def _parse_decision_log(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _DECISION_RE.match(line.strip())
        if not m:
            continue
        ts_id, p_from, p_to, pressure, reason = m.groups()
        rows.append(
            {
                "intersection_id": ts_id,
                "phase_from": int(p_from),
                "phase_to": int(p_to),
                "pressure": float(pressure),
                "reason": reason.strip(),
                "phase_changed": int(p_from) != int(p_to),
            }
        )
    return rows


def _representative_decisions(rows: list[dict[str, Any]], *, limit: int = 6) -> list[dict[str, Any]]:
    if not rows:
        return []
    seen: set[tuple[str, int, int]] = set()
    picked: list[dict[str, Any]] = []
    changes = [r for r in rows if r["phase_changed"]]
    for r in sorted(changes, key=lambda x: x["pressure"], reverse=True):
        key = (r["intersection_id"], r["phase_from"], r["phase_to"])
        if key in seen:
            continue
        seen.add(key)
        picked.append(r)
        if len(picked) >= limit:
            break
    if len(picked) < limit:
        for r in rows[-limit:]:
            if r not in picked:
                picked.append(r)
    return picked[:limit]


def _fmt_num(value: float | int, *, decimals: int = 1) -> str:
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.{decimals}f}"


def _fmt_pct(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def _executive_paragraph(
    *,
    fixed: dict[str, Any] | None,
    adaptive: dict[str, Any] | None,
    camera: dict[str, Any] | None,
    deltas: dict[str, float] | None,
) -> str:
    parts: list[str] = [
        "This run demonstrates the **QVET.AI prototype pipeline**: real-world-style **camera perception** "
        "produces a normalized traffic state; a **queue-pressure decision engine** coordinates adaptive "
        "signal phases in a **SUMO multi-intersection simulation**; results are compared against a "
        "**fixed-time baseline** and exported as metrics, logs, and dashboards for technical review."
    ]
    if fixed and adaptive and deltas:
        scenario = fixed.get("scenario", "grid simulation")
        wait = deltas["waiting_time_delta_pct"]
        parts.append(
            f" On scenario `{scenario}`, adaptive control reduced total network waiting time by "
            f"**{_fmt_pct(wait)}** and average queue length by **{_fmt_pct(deltas['avg_queue_delta_pct'])}** "
            f"while maintaining comparable throughput ({_fmt_pct(deltas['throughput_delta_pct'])})."
        )
    if camera:
        parts.append(
            f" Camera perception processed **{camera['frames']:,}** frames with **{camera['total_crossed']}** "
            f"line crossings and final state confidence **`{camera['final_confidence']}`**."
        )
    parts.append(
        " Hardware pilot integration is represented by stubs only; this report documents **software validation**, "
        "not live city deployment."
    )
    return "".join(parts)


def build_demo_report_markdown() -> str:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    fixed = _load_metrics_csv(FIXED_TIME_METRICS)
    adaptive = _load_metrics_csv(QVET_AI_METRICS)
    camera = _load_camera_summary(CAMERA_COUNTS_CSV)
    profile = _infer_camera_profile() if camera else None
    decisions = _parse_decision_log(QVET_AI_DECISIONS)
    rep_decisions = _representative_decisions(decisions)
    deltas = compare_summaries(fixed, adaptive) if fixed and adaptive else None

    lines: list[str] = [
        "# QVET.AI  -  Technical Demo Report",
        "",
        "| | |",
        "|---|---|",
        f"| **Generated** | {generated_at} |",
        f"| **Prototype** | QVET.AI v{__version__} |",
        f"| **Document** | `{_rel(DEMO_REPORT)}` |",
        "",
        "---",
        "",
        "## 1. Executive Summary",
        "",
        _executive_paragraph(fixed=fixed, adaptive=adaptive, camera=camera, deltas=deltas),
        "",
        "---",
        "",
        "## 2. Architecture Trace",
        "",
        "End-to-end path validated in this repository:",
        "",
        "```",
        "Camera Perception  →  Traffic State  →  Decision Engine  →  SUMO Simulation",
        "       ↓                    ↓                  ↓                    ↓",
        "   Metrics & CSV      Normalized          Phase logs         Baseline vs",
        "   Annotated video    TrafficState        Pressure scores    Adaptive KPIs",
        "                                                                    ↓",
        "                                              Pilot Integration (stubs / future APIs)",
        "```",
        "",
        "| Layer | Role in this demo | Evidence |",
        "|-------|-------------------|----------|",
        "| **Camera Perception** | YOLO + tracking, ROI + counting lines | Annotated MP4, counts CSV |",
        "| **Traffic State** | Unified queue, flow, density, confidence | State blocks in camera run + SUMO adapter |",
        "| **Decision Engine** | Queue-pressure phase selection per intersection | `qvet_ai_decisions.log`, decision replay |",
        "| **SUMO Simulation** | 4×4 network, 16 intersections, 1800s | `fixed_time_*` vs `qvet_ai_*` metrics |",
        "| **Metrics** | KPI comparison, demo report, dashboard | This document + Streamlit |",
        "| **Pilot Integration** | Controller / camera API stubs | `qvet_demo/integration/*_stub.py` |",
        "",
        "---",
        "",
        "## 3. Camera Perception Summary",
        "",
    ]

    if camera and profile:
        lines_cfg = ", ".join(
            f"`{ln.id}` ({ln.direction})" for ln in profile.counting_lines
        ) or "_none_"
        video = profile.video or "`sample_videos/street.mp4` (typical demo)"
        lines.extend(
            [
                "| Field | Value |",
                "|-------|-------|",
                f"| Video path | `{video}` |",
                f"| Camera profile | `{_rel(REPO_ROOT / 'qvet_demo' / 'config' / 'camera_profiles' / f'{profile.camera_id}.yaml')}` |",
                f"| Camera ID | `{profile.camera_id}` |",
                f"| ROI | Active  -  {len(profile.roi_polygon)}-point polygon (traffic-relevant road) |",
                f"| Counting lines | {lines_cfg} |",
                "| Model | `yolov8s.pt` (presentation demo default) |",
                "| Confidence threshold | ≥ 0.45 (presentation mode) |",
                f"| Avg visible vehicles (ROI) | **{camera['avg_visible']}** |",
                f"| Total flow (line crossings) | **{camera['total_crossed']}** |",
                f"| State confidence (final) | `{camera['final_confidence']}` |",
                f"| Annotated video | `{_rel(CAMERA_ANNOTATED_MP4)}` |",
                "",
                "**Interpretation:** Occupancy in the ROI estimates how crowded the approach is; "
                "counting-line crossings estimate **flow** feeding `TrafficState.flow_rate`. "
                "Calibration overlay documents geometry for operators.",
                "",
            ]
        )
        if camera.get("flow_by_line"):
            lines.append("| Line | Crossings |")
            lines.append("|------|-----------|")
            for lid, cnt in camera["flow_by_line"].items():
                lines.append(f"| `{lid}` | {cnt} |")
            lines.append("")
    elif camera:
        lines.extend(
            [
                "| Field | Value |",
                "|-------|-------|",
                f"| Frames | {camera['frames']:,} |",
                f"| Avg visible (ROI) | {camera['avg_visible']} |",
                f"| Total flow | {camera['total_crossed']} |",
                f"| State confidence | `{camera['final_confidence']}` |",
                f"| Annotated video | `{_rel(CAMERA_ANNOTATED_MP4)}` |",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "_Camera perception not run in this session._",
                "",
                "```powershell",
                "python -m qvet_demo.cli.qvet camera --video .\\sample_videos\\street.mp4 "
                "--presentation-mode --camera-profile qvet_demo\\config\\camera_profiles\\street.yaml",
                "```",
                "",
            ]
        )

    lines.extend(["---", "", "## 4. Decision Engine Summary", ""])

    if adaptive or decisions:
        intersections = int(adaptive.get("intersections", 16)) if adaptive else 16
        lines.extend(
            [
                "| Field | Value |",
                "|-------|-------|",
                "| Controller | **Queue-pressure adaptive** (`select_phase_by_pressure`) |",
                f"| Controlled intersections | **{intersections}** |",
                "| Selection rule | Highest pressure phase wins; ties hold current phase |",
                f"| Decisions in log (sample) | {len(decisions)} lines |",
                f"| Phase changes (logged sample) | {sum(1 for d in decisions if d['phase_changed'])} |",
                "",
                "**How decisions are selected:** Each control step, every intersection observation is scored. "
                "The engine picks the green phase with the **highest queue pressure**. When pressure favors another "
                "phase, SUMO switches; otherwise the signal holds. Decisions are **explainable** (pressure + reason string).",
                "",
            ]
        )
        if rep_decisions:
            lines.extend(
                [
                    "### Representative decisions",
                    "",
                    "| Intersection | Phase change | Pressure | Reason |",
                    "|--------------|--------------|----------|--------|",
                ]
            )
            for d in rep_decisions:
                phase = (
                    f"{d['phase_from']} → {d['phase_to']}"
                    if d["phase_changed"]
                    else f"hold {d['phase_to']}"
                )
                lines.append(
                    f"| {d['intersection_id']} | {phase} | {d['pressure']:.3f} | {d['reason']} |"
                )
            lines.append("")

        if DECISION_REPLAY_MD.exists():
            lines.extend(
                [
                    f"**Detailed replay:** See [`{_rel(DECISION_REPLAY_MD)}`]({_rel(DECISION_REPLAY_MD)}) "
                    f"(generate with `python -m qvet_demo.cli.qvet decision-replay`).",
                    "",
                ]
            )
        else:
            lines.append(
                "Run `python -m qvet_demo.cli.qvet decision-replay` after adaptive simulation for a Rich replay + markdown export."
            )
            lines.append("")
    else:
        lines.extend(
            [
                "_No adaptive simulation or decision log found._",
                "",
                "```powershell",
                "python -m qvet_demo.cli.qvet simulate --mode adaptive",
                "python -m qvet_demo.cli.qvet decision-replay",
                "```",
                "",
            ]
        )

    lines.extend(["---", "", "## 5. Baseline vs Adaptive Metrics", ""])

    if fixed and adaptive and deltas:
        lines.extend(
            [
                "| KPI | Fixed-time | QVET adaptive | Improvement |",
                "|-----|------------|---------------|-------------|",
                f"| Total waiting time | {_fmt_num(fixed['total_waiting_time'])} | {_fmt_num(adaptive['total_waiting_time'])} | **{_fmt_pct(deltas['waiting_time_delta_pct'])}** |",
                f"| Average queue length | {_fmt_num(fixed['avg_queue_length'])} | {_fmt_num(adaptive['avg_queue_length'])} | **{_fmt_pct(deltas['avg_queue_delta_pct'])}** |",
                f"| Throughput (arrived) | {int(fixed['throughput']):,} | {int(adaptive['throughput']):,} | **{_fmt_pct(deltas['throughput_delta_pct'])}** |",
                "",
                f"Scenario: `{fixed.get('scenario', ' - ')}` · Duration: {int(fixed.get('sim_seconds', 0)):,} s · "
                f"Control steps: {int(adaptive.get('control_steps', 0)):,}",
                "",
                "Positive improvement % on waiting time and queue means **less congestion** under adaptive control.",
                "",
            ]
        )
    else:
        lines.append("_Run both simulation modes to populate this section._")
        lines.append("")

    lines.extend(["---", "", "## 6. Pilot Readiness Interpretation", ""])
    lines.extend(
        [
            "### What this prototype validates",
            "",
            "- **Perception → state:** Camera and SUMO inputs map to the same `TrafficState` abstraction.",
            "- **Decision logic:** Multi-intersection coordination improves network KPIs vs fixed timing in simulation.",
            "- **Observability:** Tagged logs, CSV timeseries, decision replay, and dashboard support technical audit.",
            "",
            "### What still requires live pilot integration",
            "",
            "- **Real controllers:** Phase commands must be sent via city SDK / NTCIP (see integration stubs).",
            "- **Live sensors:** RTSP cameras, loops, or connected-vehicle feeds replace file-based video.",
            "- **Safety ops:** Watchdog, manual override, and revert-to-fixed-time policies in production.",
            "",
            "### How real assets would connect",
            "",
            "| Asset | Connection |",
            "|-------|------------|",
            "| Cameras / detectors | Edge inference or central stream → perception → `TrafficState` |",
            "| Traffic controllers | Decision engine output → phase command API per intersection |",
            "| Operations center | Dashboard + `demo_report.md` + decision replay for supervisors |",
            "",
            "---",
            "",
            "## 7. Technical Limitations",
            "",
            "| Limitation | Impact |",
            "|------------|--------|",
            "| **Camera count accuracy** | Depends on calibration quality, model choice, and tracking stability |",
            "| **Single demo video** | Metrics reflect one viewpoint, not city-wide coverage |",
            "| **SUMO simulation** | Validates algorithms, not real-world latency, drivers, or weather |",
            "| **Decision log sample** | Log retains recent decisions only (not full 30-minute trace) |",
            "| **Hardware integration** | Stubs only  -  no live signal control in this repository |",
            "| **No production SLA** | Research / prototype demo, not certified for deployment |",
            "",
            "---",
            "",
            "## 8. Artifact Inventory",
            "",
            "| Artifact | Path | Status |",
            "|----------|------|--------|",
            f"| Annotated camera video | `{_rel(CAMERA_ANNOTATED_MP4)}` | {_file_status(CAMERA_ANNOTATED_MP4)} |",
            f"| Calibration overlay | `{_rel(CALIBRATION_OVERLAY_JPG)}` | {_file_status(CALIBRATION_OVERLAY_JPG)} |",
            f"| Calibration report | `{_rel(CALIBRATION_REPORT_MD)}` | {_file_status(CALIBRATION_REPORT_MD)} |",
            f"| Camera counts CSV | `{_rel(CAMERA_COUNTS_CSV)}` | {_file_status(CAMERA_COUNTS_CSV)} |",
            f"| Fixed-time metrics | `{_rel(FIXED_TIME_METRICS)}` | {_file_status(FIXED_TIME_METRICS)} |",
            f"| Adaptive metrics | `{_rel(QVET_AI_METRICS)}` | {_file_status(QVET_AI_METRICS)} |",
            f"| Fixed-time timeseries | `{_rel(FIXED_TIME_STEPS)}` | {_file_status(FIXED_TIME_STEPS)} |",
            f"| Adaptive timeseries | `{_rel(QVET_AI_STEPS)}` | {_file_status(QVET_AI_STEPS)} |",
            f"| Decision log | `{_rel(QVET_AI_DECISIONS)}` | {_file_status(QVET_AI_DECISIONS)} |",
            f"| Decision replay report | `{_rel(DECISION_REPLAY_MD)}` | {_file_status(DECISION_REPLAY_MD)} |",
            f"| Decision timeline CSV | `{_rel(DECISION_TIMELINE_CSV)}` | {_file_status(DECISION_TIMELINE_CSV)} |",
            "",
            "**Commands for operators**",
            "",
            "```powershell",
            "python -m qvet_demo.cli.qvet dashboard          # Streamlit KPI + decision replay",
            "python -m qvet_demo.cli.qvet decision-replay  # Terminal + outputs/decision_replay.md",
            "python -m qvet_demo.cli.qvet report             # Regenerate this document",
            "```",
            "",
            "---",
            "",
            "*Auto-generated by QVET.AI telemetry. Regenerate after each demo session with "
            "`python -m qvet_demo.cli.qvet report` or at the end of `demo-sequence`.*",
            "",
        ]
    )

    return "\n".join(lines)


def write_demo_report(path: Path | None = None) -> Path:
    ensure_output_dir()
    out = path or DEMO_REPORT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_demo_report_markdown(), encoding="utf-8")
    return out
