"""Human-readable decision traces for demos and logs."""

from __future__ import annotations

from typing import Any


def format_decision_line(ts_id: str, decision: dict[str, Any]) -> str:
    phase_scores = decision.get("phase_scores", [])
    if not phase_scores:
        return (
            f"intersection={ts_id} phase={decision['selected_phase']} "
            f"reason=\"{decision.get('reason', 'hold')}\""
        )
    max_score = max(phase_scores)
    return (
        f"intersection={ts_id} phase={decision['current_phase']}->{decision['selected_phase']} "
        f"pressure={max_score:.3f} reason=\"{decision.get('reason', '')}\""
    )


def format_decision_log(ts_id: str, decision: dict[str, Any]) -> str:
    """Legacy-friendly single-line format (still used in decision log file)."""
    phase_scores = decision.get("phase_scores", [])
    if not phase_scores:
        return f"[Decision] {ts_id}: kept phase {decision['selected_phase']} ({decision.get('reason', '')})"
    max_score = max(phase_scores)
    return (
        f"[Decision] {ts_id}: phase {decision['current_phase']} -> {decision['selected_phase']} | "
        f"pressure={max_score:.3f} ({decision.get('reason', '')})"
    )
