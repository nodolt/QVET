"""QVET.AI metrics dashboard (Streamlit)."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

try:
    from qvet_demo.config.settings import FIXED_TIME_METRICS, QVET_AI_METRICS
    from qvet_demo.dashboard.components import (
        inject_dashboard_styles,
        load_summary_csv,
        render_decision_replay,
        render_hero,
        render_network_charts,
        render_mode_comparison,
        render_page_header,
        render_quantum_verse_flow,
    )
    from qvet_demo.telemetry.metrics import compare_summaries
except ModuleNotFoundError as exc:
    if exc.name != "qvet_demo":
        raise
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    from qvet_demo.config.settings import FIXED_TIME_METRICS, QVET_AI_METRICS
    from qvet_demo.dashboard.components import (
        inject_dashboard_styles,
        load_summary_csv,
        render_decision_replay,
        render_hero,
        render_network_charts,
        render_mode_comparison,
        render_page_header,
        render_quantum_verse_flow,
    )
    from qvet_demo.telemetry.metrics import compare_summaries


def main() -> None:
    st.set_page_config(
        page_title="QVET.AI | Quantum Verse",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    inject_dashboard_styles()

    render_page_header()

    fixed = load_summary_csv(FIXED_TIME_METRICS)
    qvet = load_summary_csv(QVET_AI_METRICS)

    if fixed is None or qvet is None:
        st.markdown(
            '<p class="qvet-empty">Run the fixed-time and Quantum Verse simulations, then refresh.</p>',
            unsafe_allow_html=True,
        )
        return

    deltas = compare_summaries(fixed.to_dict(), qvet.to_dict())
    render_quantum_verse_flow()
    render_hero(fixed, qvet, deltas)
    render_mode_comparison(fixed, qvet)
    render_network_charts()
    render_decision_replay()


if __name__ == "__main__":
    main()
