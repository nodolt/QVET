"""QVET Autonomy capture, replay, and product-track CLI."""

from __future__ import annotations

import argparse
import json
import platform
from collections.abc import Sequence
from pathlib import Path

from qvet_autonomy import __version__
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionReader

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
    capture = subcommands.add_parser(
        "capture-fixture", help="Write a deterministic multimodal MCAP session"
    )
    capture.add_argument("--output", required=True, help="Destination .mcap path")
    capture.add_argument(
        "--duration", type=float, default=10.0, help="Capture duration in seconds"
    )
    capture.add_argument("--seed", type=int, default=42, help="Deterministic seed")
    replay = subcommands.add_parser(
        "replay", help="Validate and summarize a QVET MCAP session"
    )
    replay.add_argument("--input", required=True, help="Source .mcap path")
    replay.add_argument(
        "--json", action="store_true", help="Emit the summary as JSON"
    )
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
    if command == "capture-fixture":
        output = _string_argument(args, "output")
        duration = _float_argument(args, "duration")
        seed = _integer_argument(args, "seed")
        try:
            result = generate_deterministic_fixture(
                Path(output), duration_s=duration, seed=seed
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(
            json.dumps(
                {
                    "output": str(result.output_path),
                    "session_id": result.session_id,
                    "duration_s": result.duration_s,
                    "total_frames": result.total_messages,
                    "radar_detections": result.radar_detections,
                    "seed": seed,
                },
                sort_keys=True,
            )
        )
        return 0
    if command == "replay":
        input_path = _string_argument(args, "input")
        try:
            summary = SessionReader(input_path).summary()
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        if bool(getattr(args, "json", False)):
            print(json.dumps(summary.to_dict(), sort_keys=True))
        else:
            print(f"Duration: {summary.duration_s:.3f} s")
            print(f"Total frames: {summary.total_frames}")
            print(f"Radar detections: {summary.radar_detections}")
            print(f"Pose samples: {summary.pose_samples}")
            print(f"Health samples: {summary.health_samples}")
            print(f"Byte size: {summary.byte_size}")
        return 0
    phases = {"build-world": 3, "missions": 5}
    return _stub(command, phases[command])


def _string_argument(namespace: argparse.Namespace, name: str) -> str:
    value = getattr(namespace, name, None)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _float_argument(namespace: argparse.Namespace, name: str) -> float:
    value = getattr(namespace, name, None)
    if not isinstance(value, float):
        raise TypeError(f"{name} must be a float")
    return value


def _integer_argument(namespace: argparse.Namespace, name: str) -> int:
    value = getattr(namespace, name, None)
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
