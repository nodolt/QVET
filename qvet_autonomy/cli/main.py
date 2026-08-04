"""Phase 1 CLI namespace for QVET Autonomy."""

from __future__ import annotations

import argparse
import json
import platform
from collections.abc import Sequence

from qvet_autonomy import __version__

SCHEMA_VERSIONS = (
    "qvet.mobile_pose/1",
    "qvet.observation_chunk/1",
    "qvet.mobile_observation/1",
    "qvet.world_tile/1",
    "qvet.behavior_event/1",
    "qvet.mapping_mission/1",
    "qvet.reward_quote/1",
    "qvet.settlement_receipt/1",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qvet-autonomy",
        description="QVET Autonomy environment-intelligence CLI",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("status", help="Show package, adapter, and schema status")
    subcommands.add_parser("capture-fixture", help="Phase 2 mobile capture fixture command")
    subcommands.add_parser("replay", help="Phase 2 deterministic session replay command")
    subcommands.add_parser("build-world", help="Phase 3 WorldGraph tile command")
    subcommands.add_parser("missions", help="Phase 5 mapping mission command")
    return parser


def _stub(command: str, phase: int) -> int:
    print(
        json.dumps(
            {
                "command": command,
                "status": "planned",
                "phase": phase,
                "message": f"{command} is reserved for Phase {phase}",
            },
            sort_keys=True,
        )
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = getattr(args, "command", None)
    if not isinstance(command, str):
        parser.error("a command is required")
    if command == "status":
        print(
            json.dumps(
                {
                    "product": "QVET Autonomy",
                    "version": __version__,
                    "python": platform.python_version(),
                    "architecture": platform.machine(),
                    "radar_primary_band_ghz": "76-81",
                    "registered_adapters": ["qvet_radar_v1"],
                    "schema_versions": list(SCHEMA_VERSIONS),
                },
                sort_keys=True,
            )
        )
        return 0
    phases = {"capture-fixture": 2, "replay": 2, "build-world": 3, "missions": 5}
    return _stub(command, phases[command])


if __name__ == "__main__":
    raise SystemExit(main())
