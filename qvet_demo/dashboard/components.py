"""Streamlit UI components for QVET demo dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from qvet_demo.config.settings import (
    DECISION_TIMELINE_CSV,
    FIXED_TIME_METRICS,
    FIXED_TIME_STEPS,
    QVET_AI_METRICS,
    QVET_AI_STEPS,
)
from qvet_demo.telemetry.decision_replay import (
    load_replay_bundle,
    select_representative,
    write_replay_artifacts,
)
from qvet_demo.telemetry.metrics import compare_summaries, simulated_congestion_delta_pct

QUANTUM_VERSE_STEPS = (
    ("Ingest", "Live traffic state from sensors and simulation"),
    ("Estimate", "Normalized queue and flow at each intersection"),
    ("Coordinate", "Shared state across the network"),
    ("Decide", "Queue-pressure phase selection"),
    ("Execute", "Signal timing within safety constraints"),
)


def inject_dashboard_styles() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }
        section.main > div { max-width: 1180px; padding-top: 1.5rem; }
        .qvet-eyebrow {
            font-size: 0.72rem; letter-spacing: 0.14em; text-transform: uppercase;
            color: #60a5fa; margin: 0 0 0.35rem 0;
        }
        .qvet-title {
            font-size: 2rem; font-weight: 700; color: #f9fafb; margin: 0;
            line-height: 1.15;
        }
        .qvet-lead {
            font-size: 1rem; color: #9ca3af; margin: 0.55rem 0 0 0; max-width: 52rem;
        }
        .qvet-flow {
            display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 1.25rem 0 1.5rem 0;
        }
        .qvet-flow-step {
            flex: 1 1 9rem; background: #161b24; border: 1px solid #2a3142;
            border-radius: 10px; padding: 0.65rem 0.75rem;
        }
        .qvet-flow-step strong {
            display: block; font-size: 0.78rem; color: #e5e7eb; margin-bottom: 0.2rem;
        }
        .qvet-flow-step span {
            font-size: 0.72rem; color: #6b7280; line-height: 1.35;
        }
        .qvet-hero {
            background: linear-gradient(125deg, #121820 0%, #1a2433 50%, #10151d 100%);
            border: 1px solid #2f3a4d; border-radius: 14px;
            padding: 1.4rem 1.5rem; margin-bottom: 1rem;
        }
        .qvet-hero-kicker {
            font-size: 0.75rem; letter-spacing: 0.1em; text-transform: uppercase;
            color: #93c5fd; margin: 0 0 0.25rem 0;
        }
        .qvet-hero-value {
            font-size: 3.4rem; font-weight: 800; color: #fbbf24;
            line-height: 1; margin: 0;
        }
        .qvet-hero-note {
            font-size: 0.9rem; color: #9ca3af; margin: 0.5rem 0 0 0;
        }
        .qvet-mode-card {
            background: #161b24; border: 1px solid #2a3142; border-radius: 12px;
            padding: 1rem 1.1rem; height: 100%;
        }
        .qvet-mode-card h4 {
            margin: 0 0 0.7rem 0; font-size: 0.95rem; font-weight: 600;
        }
        .qvet-mode-baseline h4 { color: #f87171; }
        .qvet-mode-qverse h4 { color: #4ade80; }
        .qvet-stat {
            display: flex; justify-content: space-between;
            font-size: 0.86rem; color: #d1d5db; margin: 0.35rem 0;
            padding-bottom: 0.3rem; border-bottom: 1px solid #232a36;
        }
        .qvet-stat span:last-child { font-weight: 600; color: #f3f4f6; }
        .qvet-section {
            font-size: 1rem; font-weight: 600; color: #e5e7eb;
            margin: 1.25rem 0 0.6rem 0;
        }
        .qvet-empty {
            color: #9ca3af; font-size: 0.95rem; margin-top: 2rem;
        }
        div[data-testid="stMetric"] {
            background: #161b24; border: 1px solid #2a3142;
            border-radius: 10px; padding: 0.6rem 0.8rem;
        }
        div[data-testid="stMetricLabel"] { font-size: 0.76rem !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def load_summary_csv(path: Path) -> pd.Series | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    return df.iloc[0]


def load_steps_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    return df


def render_page_header() -> None:
    st.markdown(
        """
        <p class="qvet-eyebrow">Quantum Verse decision engine</p>
        <h1 class="qvet-title">QVET.AI</h1>
        <p class="qvet-lead">
            Local decisions and shared network intelligence. The Quantum Verse engine
            reads live traffic state, scores queue pressure, and coordinates signal phases
            across the city network.
        </p>
        """,
        unsafe_allow_html=True,
    )


def render_quantum_verse_flow() -> None:
    steps_html = "".join(
        f'<div class="qvet-flow-step"><strong>{label}</strong><span>{detail}</span></div>'
        for label, detail in QUANTUM_VERSE_STEPS
    )
    st.markdown(f'<div class="qvet-flow">{steps_html}</div>', unsafe_allow_html=True)


def render_hero(fixed: pd.Series, qvet: pd.Series, deltas: dict[str, float]) -> None:
    congestion = simulated_congestion_delta_pct(deltas)
    intersections = int(qvet.get("intersections", 16) or 16)
    sim_s = int(qvet.get("sim_seconds", 0) or 0)
    st.markdown(
        f"""
        <div class="qvet-hero">
          <p class="qvet-hero-kicker">Network outcome</p>
          <p class="qvet-hero-value">{congestion:.0f}%</p>
          <p class="qvet-hero-note">
            Lower congestion versus fixed-time control on the same {intersections}-intersection
            network, identical demand, {sim_s}s evaluation window.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Waiting time", f"{deltas['waiting_time_delta_pct']:.1f}% lower")
    c2.metric("Queue pressure", f"{deltas['avg_queue_delta_pct']:.1f}% lower")
    c3.metric("Throughput", f"{deltas['throughput_delta_pct']:+.1f}%")


def render_mode_comparison(fixed: pd.Series, qvet: pd.Series) -> None:
    st.markdown('<p class="qvet-section">Control comparison</p>', unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown(
            f"""
            <div class="qvet-mode-card qvet-mode-baseline">
              <h4>Fixed-time baseline</h4>
              <div class="qvet-stat"><span>Network waiting</span><span>{fixed['total_waiting_time']:,.0f}</span></div>
              <div class="qvet-stat"><span>Average queue</span><span>{fixed['avg_queue_length']:.1f}</span></div>
              <div class="qvet-stat"><span>Throughput</span><span>{int(fixed['throughput'])}</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            f"""
            <div class="qvet-mode-card qvet-mode-qverse">
              <h4>Quantum Verse control</h4>
              <div class="qvet-stat"><span>Network waiting</span><span>{qvet['total_waiting_time']:,.0f}</span></div>
              <div class="qvet-stat"><span>Average queue</span><span>{qvet['avg_queue_length']:.1f}</span></div>
              <div class="qvet-stat"><span>Throughput</span><span>{int(qvet['throughput'])}</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_network_charts() -> None:
    fixed_steps = load_steps_csv(FIXED_TIME_STEPS)
    qvet_steps = load_steps_csv(QVET_AI_STEPS)
    if fixed_steps is None or qvet_steps is None or "step" not in fixed_steps.columns:
        return

    st.markdown('<p class="qvet-section">Network congestion over time</p>', unsafe_allow_html=True)
    by_step = qvet_steps.set_index("step")
    queue_df = pd.DataFrame(
        {
            "Time (s)": fixed_steps["step"],
            "Fixed-time": fixed_steps.get("agents_total_stopped", 0),
            "Quantum Verse": by_step.reindex(fixed_steps["step"])
            .get("agents_total_stopped", 0)
            .ffill(),
        }
    )
    st.line_chart(queue_df, x="Time (s)", y=["Fixed-time", "Quantum Verse"])


def render_decision_replay() -> None:
    st.markdown('<p class="qvet-section">Quantum Verse decisions</p>', unsafe_allow_html=True)

    bundle = load_replay_bundle()
    if bundle.missing and not bundle.decisions:
        return

    if bundle.decisions:
        write_replay_artifacts(bundle)

    table_col, chart_col = st.columns([1.15, 1], gap="medium")
    representative = select_representative(bundle.decisions)
    if representative:
        with table_col:
            rep_df = pd.DataFrame(
                [
                    {
                        "Time (s)": rec.sim_time_sec,
                        "Intersection": f"J{str(rec.intersection_id)[-3:]}",
                        "Phase": f"{rec.phase_from} to {rec.phase_to}",
                        "Pressure": round(rec.pressure, 2),
                    }
                    for rec in representative[:6]
                ]
            )
            st.dataframe(rep_df, width="stretch", hide_index=True)

    if bundle.decisions:
        with chart_col:
            top = sorted(bundle.decisions, key=lambda r: r.pressure, reverse=True)[:6]
            st.bar_chart(
                pd.DataFrame(
                    {
                        "pressure": [r.pressure for r in top],
                        "intersection": [f"J{str(r.intersection_id)[-3:]}" for r in top],
                    }
                ),
                x="intersection",
                y="pressure",
            )

    if DECISION_TIMELINE_CSV.exists():
        timeline = pd.read_csv(DECISION_TIMELINE_CSV)
        if not timeline.empty and "sim_time_sec" in timeline.columns:
            changes = timeline[timeline["phase_changed"] == True]  # noqa: E712
            if not changes.empty:
                st.line_chart(changes.groupby("sim_time_sec")["pressure"].max())


# Backward-compatible aliases
def render_architecture_sidebar(**_kwargs) -> None:
    pass


def render_hero_banner(fixed: pd.Series, qvet: pd.Series, deltas: dict[str, float]) -> None:
    render_hero(fixed, qvet, deltas)


def render_benchmark_hero(fixed: pd.Series, qvet: pd.Series, deltas: dict[str, float]) -> None:
    render_hero(fixed, qvet, deltas)


def render_metric_cards(fixed: pd.Series, qvet: pd.Series) -> None:
    deltas = compare_summaries(fixed.to_dict(), qvet.to_dict())
    c1, c2, c3 = st.columns(3)
    c1.metric("Waiting time", f"{deltas['waiting_time_delta_pct']:.1f}% lower")
    c2.metric("Queue pressure", f"{deltas['avg_queue_delta_pct']:.1f}% lower")
    c3.metric("Throughput", f"{deltas['throughput_delta_pct']:+.1f}%")


def render_metric_strip(fixed: pd.Series, qvet: pd.Series, deltas: dict[str, float]) -> None:
    render_metric_cards(fixed, qvet)


def render_comparison_columns(fixed: pd.Series, qvet: pd.Series, deltas: dict[str, float]) -> None:
    _ = deltas
    render_mode_comparison(fixed, qvet)


def render_timeseries_comparison() -> None:
    render_network_charts()


def render_bar_comparison(fixed: pd.Series, qvet: pd.Series) -> None:
    chart_df = pd.DataFrame(
        [
            {"Mode": "Fixed-time", "Metric": "Waiting", "Value": float(fixed["total_waiting_time"])},
            {"Mode": "Quantum Verse", "Metric": "Waiting", "Value": float(qvet["total_waiting_time"])},
            {"Mode": "Fixed-time", "Metric": "Queue", "Value": float(fixed["avg_queue_length"])},
            {"Mode": "Quantum Verse", "Metric": "Queue", "Value": float(qvet["avg_queue_length"])},
        ]
    )
    st.bar_chart(chart_df, x="Metric", y="Value", color="Mode")


def render_decisions() -> None:
    render_decision_replay()


def render_pilot_readiness() -> None:
    pass


def render_video_footer() -> None:
    pass


def render_run_metadata(fixed: pd.Series, qvet: pd.Series) -> None:
    deltas = compare_summaries(fixed.to_dict(), qvet.to_dict())
    st.json(
        {
            "simulated_congestion_reduction_pct": round(simulated_congestion_delta_pct(deltas), 1),
            "artifacts": [str(FIXED_TIME_METRICS), str(QVET_AI_METRICS)],
        }
    )
