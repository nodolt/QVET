"""CLI handler for decision-replay command."""

from __future__ import annotations

import argparse
from pathlib import Path

from qvet_demo.config.settings import DECISION_REPLAY_MD, DECISION_TIMELINE_CSV, REPO_ROOT
from qvet_demo.telemetry.decision_replay import (
    ai_explanation_block,
    load_replay_bundle,
    select_representative,
    write_replay_artifacts,
)
from qvet_demo.telemetry.console_ui import get_console
from qvet_demo.telemetry.event_logger import get_logger


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def cmd_decision_replay(args: argparse.Namespace) -> int:
    ui = get_console()
    log = get_logger()
    ui.print_decision_replay_banner()

    bundle = load_replay_bundle()
    if bundle.missing and not bundle.decisions:
        ui.print_setup_errors(
            [
                "Required artifacts missing:\n  " + "\n  ".join(bundle.missing),
                "Run adaptive simulation first:\n"
                "  python -m qvet_demo.cli.qvet simulate --mode adaptive",
            ]
        )
        return 1

    if not bundle.decisions:
        log.pilot("Decision log is empty  -  run adaptive simulation first")
        return 1

    md_path, csv_path = write_replay_artifacts(bundle)
    representative = select_representative(
        bundle.decisions,
        latest_n=args.latest,
        top_pressure_n=args.top_pressure,
    )

    explanation = ai_explanation_block(bundle.metrics)
    plain_explanation = explanation.replace("## AI decision explanation\n\n", "").strip()
    ui.print_ai_decision_explanation(plain_explanation)
    ui.print_decision_replay_table(representative)
    ui.print_decision_interpretations(representative, max_rows=args.interpretations)

    log.artifact(f"decision_replay={md_path}")
    log.artifact(f"decision_timeline={csv_path}")
    log.metric(f"parsed_decisions={len(bundle.decisions)} representative={len(representative)}")
    log.pilot("open decision_replay.md for operator walkthrough or use Streamlit Decision Engine Replay")

    ui.print_next_steps(
        [
            f"Report:  {_rel(DECISION_REPLAY_MD)}",
            f"Timeline:  {_rel(DECISION_TIMELINE_CSV)}",
            "Dashboard:  python -m qvet_demo.cli.qvet dashboard",
        ]
    )
    return 0
