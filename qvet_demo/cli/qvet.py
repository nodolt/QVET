"""QVET.AI demo CLI entry point."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from qvet_demo.cli.banner import print_banner
from qvet_demo.config.settings import REPO_ROOT
from qvet_demo.telemetry.event_logger import get_logger
from qvet_demo.telemetry.terminal_init import init_terminal


def _apply_console_env(args: argparse.Namespace) -> None:
    if getattr(args, "plain", False):
        os.environ["QVET_PLAIN"] = "1"


def _run_with_argv(prog: str, argv: list[str], main_fn) -> None:
    sys.argv = [prog, *argv]
    main_fn()


def _print_command_footer(command: str) -> None:
    from qvet_demo.telemetry.console_ui import get_console

    ui = get_console()
    if command == "camera-calibrate":
        ui.print_next_steps(
            [
                "Open outputs/calibration_overlay.jpg  -  operator-facing ROI + line labels",
                "Open outputs/calibration_report.md  -  why calibration matters",
                "Run: qvet camera --video <same> --presentation-mode --camera-profile <yaml>",
            ]
        )
    elif command == "camera":
        ui.print_next_steps(
            [
                "Open outputs/camera_vehicle_annotated.mp4",
                "Open outputs/demo_report.md for operator walkthrough",
            ]
        )
    elif command == "report":
        get_logger().pilot(
            "Tip: Windows Terminal or VS Code terminal at 14-16pt font records best"
        )


def cmd_camera_calibrate(args: argparse.Namespace) -> int:
    from qvet_demo.perception.camera_calibrate import main as cal_main

    argv = ["--video", str(args.video)]
    if args.output_profile:
        argv.extend(["--output-profile", str(args.output_profile)])
    if args.camera_profile:
        argv.extend(["--camera-profile", str(args.camera_profile)])
    if args.camera_id:
        argv.extend(["--camera-id", args.camera_id])
    if args.roi_preset:
        argv.extend(["--roi-preset", args.roi_preset])
    if args.count_line_ratio is not None:
        argv.extend(["--count-line-ratio", str(args.count_line_ratio)])
    _run_with_argv("qvet camera-calibrate", argv, cal_main)
    return 0


def cmd_camera(args: argparse.Namespace) -> int:
    from qvet_demo.perception.camera_vehicle_count import main as cam_main

    argv = ["--video", str(args.video)]
    if args.presentation_mode:
        argv.append("--presentation-mode")
    if args.show:
        argv.append("--show")
    if args.log_every is not None:
        argv.extend(["--log-every", str(args.log_every)])
    if args.model:
        argv.extend(["--model", args.model])
    if args.conf is not None:
        argv.extend(["--conf", str(args.conf)])
    if args.roi_preset:
        argv.extend(["--roi-preset", args.roi_preset])
    if args.count_direction:
        argv.extend(["--count-direction", args.count_direction])
    if args.min_track_age is not None:
        argv.extend(["--min-track-age", str(args.min_track_age)])
    if args.min_box_area is not None:
        argv.extend(["--min-box-area", str(args.min_box_area)])
    if args.debug_detections:
        argv.append("--debug-detections")
    if args.camera_profile:
        argv.extend(["--camera-profile", str(args.camera_profile)])
    _run_with_argv("qvet camera", argv, cam_main)
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    from qvet_demo.simulation.sumo_runtime import ensure_writable_tempdir

    os.environ.setdefault("QVET_TMPDIR", str(REPO_ROOT / ".tmp"))
    ensure_writable_tempdir()

    argv: list[str] = []
    if args.gui:
        argv.append("--gui")
    if args.seconds is not None:
        argv.extend(["--seconds", str(args.seconds)])
    if args.scenario:
        argv.extend(["--scenario", args.scenario])
    if args.log_every is not None:
        argv.extend(["--log-every", str(args.log_every)])
    if args.gui_hold_seconds is not None:
        argv.extend(["--gui-hold-seconds", str(args.gui_hold_seconds)])

    if args.mode == "fixed":
        from qvet_demo.simulation.run_fixed_time import main as run_main

        _run_with_argv("qvet simulate", argv, run_main)
    else:
        from qvet_demo.simulation.run_qvet_ai import main as run_main

        _run_with_argv("qvet simulate", argv, run_main)
    return 0


def cmd_dashboard(_args: argparse.Namespace) -> int:
    log = get_logger()
    dashboard = REPO_ROOT / "qvet_demo" / "dashboard.py"
    log.section("Dashboard")
    log.boot("launching Streamlit at http://localhost:8501")
    log.artifact(f"entry={dashboard}")
    log.pilot("Press Ctrl+C here to stop the dashboard (normal for screen recording)")
    try:
        subprocess.run(
            [sys.executable, "-m", "streamlit", "run", str(dashboard)],
            cwd=str(REPO_ROOT),
            check=False,
        )
    except KeyboardInterrupt:
        log.pilot("Dashboard stopped")
        return 0
    return 0


def cmd_demo_sequence(args: argparse.Namespace) -> int:
    from qvet_demo.cli.demo_sequence import run_demo_sequence

    video = Path(args.video)
    if not video.exists():
        raise FileNotFoundError(f"Video not found: {video}")
    profile = Path(args.camera_profile)
    if not profile.exists():
        raise FileNotFoundError(f"Camera profile not found: {profile}")
    return run_demo_sequence(args)


def cmd_decision_replay(args: argparse.Namespace) -> int:
    from qvet_demo.cli.decision_replay_cmd import cmd_decision_replay as run_replay

    return run_replay(args)


def cmd_report(_args: argparse.Namespace) -> int:
    from qvet_demo.telemetry.demo_report import write_demo_report

    log = get_logger()
    path = write_demo_report()
    log.artifact(f"demo_report={path}")
    log.pilot("open in editor Markdown preview for technical walkthrough")
    return 0


def cmd_attest(args: argparse.Namespace) -> int:
    from qvet_demo.telemetry.solana_attestation import audit_commitment_artifact

    target_path = Path(args.artifact)
    if not target_path.exists():
        print(f"Artifact not found: {target_path}", file=sys.stderr)
        print(
            "Run a simulation with 'simulate' or specify an existing commitment artifact JSON file.",
            file=sys.stderr,
        )
        return 1

    try:
        result = audit_commitment_artifact(target_path)
    except Exception as exc:
        print(f"Failed to read artifact {target_path}: {exc}", file=sys.stderr)
        return 1

    if result.verified:
        print(f"verified: {target_path}")
        for name, digest in sorted(result.computed_digests.items()):
            print(f"{name}={digest}")
        return 0
    print(f"verification failed: {target_path}", file=sys.stderr)
    print(f"mismatches={','.join(result.mismatches)}", file=sys.stderr)
    return 1


def cmd_solana(args: argparse.Namespace) -> int:
    from qvet_demo.telemetry.solana_client import (
        MockSolanaLedger,
        SolanaProtocolClient,
    )

    use_mock = bool(args.mock or args.dry_run or args.rpc.startswith("mock://"))
    ledger = MockSolanaLedger(args.mock_ledger) if use_mock else None
    client = SolanaProtocolClient(
        rpc_url=args.rpc,
        mock_ledger=ledger,
        dry_run=bool(args.dry_run),
    )
    try:
        if args.solana_command == "register-node":
            receipt = client.register_node(
                intersection_id=args.intersection_id,
                keypair_path=args.keypair,
                stake_amount=args.stake_lamports,
                jurisdiction_id=args.jurisdiction_id,
                latitude_scaled=args.latitude_scaled,
                longitude_scaled=args.longitude_scaled,
                firmware_version=args.firmware_version,
            )
        elif args.solana_command == "commit-epoch":
            receipt = client.commit_epoch(
                artifact_path=args.artifact,
                keypair_path=args.keypair,
                node_pubkey=args.node,
            )
        elif args.solana_command == "verify-onchain":
            verification = client.verify_onchain(
                node_pubkey=args.node,
                epoch_index=args.epoch,
                artifact_path=args.artifact,
            )
            print(f"verified={str(verification.verified).lower()}")
            print(f"commitment_pda={verification.commitment_pda}")
            print(f"onchain_slot={verification.onchain_slot}")
            if verification.mismatches:
                print(f"mismatches={','.join(verification.mismatches)}", file=sys.stderr)
                return 1
            return 0
        else:
            raise ValueError(f"unsupported Solana command: {args.solana_command}")
    except (ConnectionError, FileNotFoundError, RuntimeError, TypeError, ValueError) as exc:
        print(f"Solana operation failed: {exc}", file=sys.stderr)
        return 1

    print(f"status={receipt.status}")
    print(f"signature={receipt.signature}")
    print(f"slot={receipt.slot}")
    print(f"node_pubkey={receipt.node_pubkey}")
    print(f"node_pda={receipt.node_pda}")
    if receipt.commitment_pda is not None:
        print(f"commitment_pda={receipt.commitment_pda}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    global_parent = argparse.ArgumentParser(add_help=False)
    global_parent.add_argument(
        "--plain",
        action="store_true",
        help="ASCII-only logs (no Rich colors)",
    )

    parser = argparse.ArgumentParser(
        prog="qvet",
        parents=[global_parent],
        description="QVET.AI prototype CLI  -  camera, simulation, dashboard, report",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -m qvet_demo.cli.qvet camera-calibrate --video .\\sample_videos\\street.mp4\n"
            "  python -m qvet_demo.cli.qvet camera --video .\\sample_videos\\street.mp4 --presentation-mode\n"
            "  python -m qvet_demo.cli.qvet simulate --mode fixed\n"
            "  python -m qvet_demo.cli.qvet simulate --scenario 4x4 --duration 60\n"
            "  python -m qvet_demo.cli.qvet attest --verify outputs/solana_epoch_commitment.json\n"
            "  python -m qvet_demo.cli.qvet solana register-node --rpc mock://localnet --intersection-id QVET-NODE-001 --mock\n"
            "  python -m qvet_demo.cli.qvet solana commit-epoch --rpc mock://localnet --artifact outputs/solana_epoch_commitment.json --mock\n"
            "  python -m qvet_demo.cli.qvet dashboard\n"
            "  python -m qvet_demo.cli.qvet report\n"
            "  python -m qvet_demo.cli.qvet decision-replay\n"
            "  python -m qvet_demo.cli.qvet demo-sequence --video .\\sample_videos\\street.mp4 "
            "--camera-profile qvet_demo\\config\\camera_profiles\\street.yaml\n"
            "\n"
            "Plain logs:  set QVET_PLAIN=1   or   add --plain to any command\n"
            "Rich recording:  set QVET_FORCE_COLOR=1  (overrides NO_COLOR in IDE terminals)\n"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_cal = sub.add_parser(
        "camera-calibrate",
        help="Interactive ROI/line calibration to YAML profile + overlay images",
    )
    p_cal.add_argument("--video", required=True, help="Input video path")
    p_cal.add_argument(
        "--output-profile",
        type=Path,
        default=None,
        help="Save clicked calibration to YAML (enables interactive mode)",
    )
    p_cal.add_argument(
        "--camera-profile",
        type=Path,
        default=None,
        help="Render overlay from existing profile",
    )
    p_cal.add_argument("--camera-id", default=None)
    p_cal.add_argument(
        "--roi-preset", default=None, choices=("none", "center-road", "full-frame")
    )
    p_cal.add_argument("--count-line-ratio", type=float, default=None)
    p_cal.set_defaults(handler=cmd_camera_calibrate)

    p_cam = sub.add_parser(
        "camera", help="Run camera perception pipeline (YOLO + tracking)"
    )
    p_cam.add_argument("--video", required=True, help="Input video path")
    p_cam.add_argument(
        "--model", default=None, help="YOLO model (default: yolov8n.pt; try yolov8s.pt)"
    )
    p_cam.add_argument(
        "--presentation-mode", action="store_true", help="Presentation-grade overlays"
    )
    p_cam.add_argument("--show", action="store_true", help="Live preview window")
    p_cam.add_argument(
        "--log-every", type=int, default=None, help="Log every N frames (default: 30)"
    )
    p_cam.add_argument(
        "--roi-preset", default=None, choices=("none", "center-road", "full-frame")
    )
    p_cam.add_argument("--count-direction", default=None, choices=("any", "up", "down"))
    p_cam.add_argument("--min-track-age", type=int, default=None)
    p_cam.add_argument("--min-box-area", type=int, default=None)
    p_cam.add_argument("--conf", type=float, default=None)
    p_cam.add_argument("--debug-detections", action="store_true")
    p_cam.add_argument(
        "--camera-profile", type=Path, default=None, help="YAML calibration profile"
    )
    p_cam.set_defaults(handler=cmd_camera)

    p_sim = sub.add_parser(
        "simulate", help="Run SUMO simulation (fixed-time or adaptive)"
    )
    p_sim.add_argument(
        "--mode",
        default="adaptive",
        choices=("fixed", "adaptive"),
        help="fixed = baseline timing, adaptive = QVET decision engine",
    )
    p_sim.add_argument("--gui", action="store_true", help="SUMO GUI")
    p_sim.add_argument(
        "--seconds",
        "--duration",
        dest="seconds",
        type=int,
        default=None,
        help="Override simulation duration in seconds",
    )
    p_sim.add_argument(
        "--scenario", default=None, help="Scenario id from demo_scenarios.yaml"
    )
    p_sim.add_argument(
        "--log-every", type=int, default=None, help="Log every N control steps"
    )
    p_sim.add_argument(
        "--gui-hold-seconds",
        type=int,
        default=None,
        help="Keep SUMO-GUI open after the run (default: scenario gui_hold_seconds)",
    )
    p_sim.set_defaults(handler=cmd_simulate)

    p_dash = sub.add_parser("dashboard", help="Launch Streamlit comparison dashboard")
    p_dash.set_defaults(handler=cmd_dashboard)

    p_rep = sub.add_parser(
        "report", help="Regenerate outputs/demo_report.md from artifacts"
    )
    p_rep.set_defaults(handler=cmd_report)

    p_attest = sub.add_parser(
        "attest", help="Verify a local Solana epoch commitment artifact"
    )
    p_attest.add_argument(
        "--verify",
        dest="artifact",
        type=Path,
        nargs="?",
        const=Path("outputs/solana_epoch_commitment.json"),
        default=Path("outputs/solana_epoch_commitment.json"),
        help="Commitment artifact to verify (default: outputs/solana_epoch_commitment.json)",
    )
    p_attest.set_defaults(handler=cmd_attest)

    p_audit = sub.add_parser(
        "audit-epoch", help="Alias for local epoch commitment verification"
    )
    p_audit.add_argument(
        "artifact",
        nargs="?",
        type=Path,
        default=Path("outputs/solana_epoch_commitment.json"),
        help="Commitment artifact to verify (default: outputs/solana_epoch_commitment.json)",
    )
    p_audit.set_defaults(handler=cmd_attest)

    p_solana = sub.add_parser(
        "solana", help="Register nodes, commit epochs, and verify QVET on-chain state"
    )
    solana_sub = p_solana.add_subparsers(dest="solana_command", required=True)

    def add_solana_runtime_options(command_parser: argparse.ArgumentParser) -> None:
        command_parser.add_argument(
            "--rpc",
            required=True,
            help="Solana JSON-RPC URL or mock://localnet",
        )
        command_parser.add_argument(
            "--mock",
            action="store_true",
            help="Use the persistent deterministic local ledger",
        )
        command_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Build and simulate locally without changing the mock ledger",
        )
        command_parser.add_argument(
            "--mock-ledger",
            type=Path,
            default=Path("outputs/solana_mock_ledger.json"),
            help="Mock ledger path (default: outputs/solana_mock_ledger.json)",
        )

    p_register = solana_sub.add_parser(
        "register-node", help="Register and bond a physical QVET node"
    )
    add_solana_runtime_options(p_register)
    p_register.add_argument("--keypair", type=Path, default=None)
    p_register.add_argument("--intersection-id", required=True)
    p_register.add_argument("--jurisdiction-id", default="QVET-GLOBAL")
    p_register.add_argument("--latitude-scaled", type=int, default=0)
    p_register.add_argument("--longitude-scaled", type=int, default=0)
    p_register.add_argument("--firmware-version", type=int, default=1)
    p_register.add_argument("--stake-lamports", type=int, default=2_000_000)
    p_register.set_defaults(handler=cmd_solana)

    p_commit = solana_sub.add_parser(
        "commit-epoch", help="Anchor a validated 60-second corridor epoch"
    )
    add_solana_runtime_options(p_commit)
    p_commit.add_argument("--keypair", type=Path, default=None)
    p_commit.add_argument(
        "--artifact",
        type=Path,
        default=Path("outputs/solana_epoch_commitment.json"),
    )
    p_commit.add_argument(
        "--node",
        default=None,
        help="Node public key for mock ledgers containing multiple nodes",
    )
    p_commit.set_defaults(handler=cmd_solana)

    p_verify = solana_sub.add_parser(
        "verify-onchain", help="Compare on-chain commitment bytes with a local artifact"
    )
    add_solana_runtime_options(p_verify)
    p_verify.add_argument("--node", required=True, help="Registered node public key")
    p_verify.add_argument("--epoch", required=True, type=int)
    p_verify.add_argument(
        "--artifact",
        type=Path,
        default=Path("outputs/solana_epoch_commitment.json"),
    )
    p_verify.set_defaults(handler=cmd_solana)

    p_replay = sub.add_parser(
        "decision-replay",
        help="Replay adaptive decision log with Rich tables + markdown/CSV export",
    )
    p_replay.add_argument(
        "--latest", type=int, default=8, help="Latest phase-change decisions to show"
    )
    p_replay.add_argument(
        "--top-pressure",
        type=int,
        default=5,
        help="Highest-pressure decisions to include",
    )
    p_replay.add_argument(
        "--interpretations",
        type=int,
        default=4,
        help="Number of 'why it matters' blocks in terminal",
    )
    p_replay.set_defaults(handler=cmd_decision_replay)

    p_demo = sub.add_parser(
        "demo-sequence",
        help="Full screen-recording demo: camera + simulations + report (Rich UI)",
    )
    p_demo.add_argument("--video", required=True, help="Camera input video")
    p_demo.add_argument(
        "--camera-profile",
        type=Path,
        required=True,
        help="YAML calibration profile",
    )
    p_demo.add_argument(
        "--model", default="yolov8s.pt", help="YOLO model (default: yolov8s.pt)"
    )
    p_demo.add_argument(
        "--presentation-mode",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Presentation-grade camera overlays (default: on)",
    )
    p_demo.add_argument(
        "--seconds",
        type=int,
        default=None,
        help="Optional SUMO duration override (shorter rehearsal)",
    )
    p_demo.add_argument("--scenario", default=None, help="SUMO scenario id")
    p_demo.set_defaults(handler=cmd_demo_sequence)

    return parser


def main(argv: list[str] | None = None) -> int:
    init_terminal()
    parser = build_parser()
    args = parser.parse_args(argv)

    _apply_console_env(args)
    get_logger(force_new=True, plain=args.plain)

    if args.command not in ("demo-sequence", "decision-replay"):
        print_banner(command=args.command)
    log = get_logger()
    log.boot(f"command={args.command}")
    code = int(args.handler(args))
    if args.command not in ("demo-sequence", "decision-replay"):
        _print_command_footer(args.command)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
