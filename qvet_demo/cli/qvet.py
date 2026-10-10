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

RECORDING_HOLD_SECONDS = 120


def _parse_node_counts(value: str) -> tuple[int, ...]:
    try:
        counts = tuple(int(item.strip()) for item in value.split(",") if item.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "node counts must be comma-separated integers"
        ) from exc
    if not counts or any(count <= 0 for count in counts):
        raise argparse.ArgumentTypeError("node counts must be positive")
    return counts


def _parse_route(value: str) -> tuple[str, ...]:
    route = tuple(item.strip() for item in value.split(",") if item.strip())
    if len(route) < 2 or len(set(route)) != len(route):
        raise argparse.ArgumentTypeError(
            "route must contain at least two unique node IDs"
        )
    return route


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
    elif args.gui and args.recording_mode:
        argv.extend(["--gui-hold-seconds", str(RECORDING_HOLD_SECONDS)])

    prior_sequence = os.environ.get("QVET_DEMO_SEQUENCE")
    prior_dashboard = os.environ.get("QVET_NO_DASHBOARD")
    if args.recording_mode:
        os.environ["QVET_DEMO_SEQUENCE"] = "1"
        os.environ["QVET_NO_DASHBOARD"] = "1"
    try:
        if args.mode == "fixed":
            from qvet_demo.simulation.run_fixed_time import main as run_main

            _run_with_argv("qvet simulate", argv, run_main)
        else:
            from qvet_demo.simulation.run_qvet_ai import main as run_main

            _run_with_argv("qvet simulate", argv, run_main)
    finally:
        _restore_environment("QVET_DEMO_SEQUENCE", prior_sequence)
        _restore_environment("QVET_NO_DASHBOARD", prior_dashboard)
    return 0


def _restore_environment(name: str, prior_value: str | None) -> None:
    if prior_value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = prior_value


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
                stake_amount=args.stake_amount,
                jurisdiction_id=args.jurisdiction_id,
                latitude_scaled=args.latitude_scaled,
                longitude_scaled=args.longitude_scaled,
                firmware_version=args.firmware_version,
                stake_mint=args.stake_mint,
                authority_stake_account=args.stake_token_account,
            )
        elif args.solana_command == "commit-epoch":
            receipt = client.commit_epoch(
                artifact_path=args.artifact,
                keypair_path=args.keypair,
                node_pubkey=args.node,
            )
        elif args.solana_command == "commit-corridor":
            receipt = client.commit_corridor(
                artifact_path=args.artifact,
                expected_node_count=args.nodes,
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
                print(
                    f"mismatches={','.join(verification.mismatches)}", file=sys.stderr
                )
                return 1
            return 0
        else:
            raise ValueError(f"unsupported Solana command: {args.solana_command}")
    except (
        ConnectionError,
        FileNotFoundError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as exc:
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


def cmd_mesh(args: argparse.Namespace) -> int:
    from qvet_demo.simulation.mesh_runtime import (
        benchmark_scalability,
        run_emergency_demo,
        run_mesh_simulation,
    )

    if args.mesh_command == "run":
        import asyncio
        from dataclasses import asdict

        report = asyncio.run(
            run_mesh_simulation(
                node_count=args.nodes,
                topology=args.topology,
                duration_seconds=args.duration,
                seed=args.seed,
                artifact_path=args.artifact,
            )
        )
        for key, value in asdict(report).items():
            print(f"{key}={value}")
        return 0
    if args.mesh_command == "benchmark-scalability":
        samples = benchmark_scalability(args.node_counts, seed=args.seed)
        for sample in samples:
            print(
                f"nodes={sample.node_count} mean_ms={sample.mean_local_compute_ms:.6f} "
                f"p99_ms={sample.p99_local_compute_ms:.6f} "
                f"ops_per_second={sample.operations_per_second:.2f} "
                f"sub_10ms={str(sample.sub_10ms).lower()}"
            )
        return 0 if all(sample.sub_10ms for sample in samples) else 1
    if args.mesh_command == "emergency-demo":
        for index, event in enumerate(run_emergency_demo(args.route)):
            print(f"step={index} state={event}")
        return 0
    raise ValueError(f"unsupported mesh command: {args.mesh_command}")


def cmd_hil(args: argparse.Namespace) -> int:
    from dataclasses import asdict

    from qvet_demo.integration.hardware.cabinet_io import run_hil_simulation

    report = run_hil_simulation(
        hours=args.hours,
        seed=args.seed,
        fail_safe_check=bool(args.fail_safe_check),
    )
    for key, value in asdict(report).items():
        print(f"{key}={value}")
    safe = (
        report.mmu_conflict_trips == 0
        and report.watchdog_faults_injected == report.watchdog_recoveries
        and report.maximum_watchdog_recovery_ms <= 500
    )
    print(f"fail_safe_verified={str(safe).lower()}")
    return 0 if safe else 1


def cmd_calibrate(args: argparse.Namespace) -> int:
    import hashlib
    import json

    from qvet_demo.perception.radar.auto_calibrate import (
        RadarAutoCalibrator,
        generate_calibration_capture,
    )

    if not args.auto_align:
        raise ValueError("calibration requires --auto-align")

    if args.keypair is None:
        signing_seed = hashlib.sha256(
            f"qvet-calibration-bench:{args.seed}".encode("utf-8")
        ).digest()
    else:
        encoded = json.loads(args.keypair.read_text(encoding="utf-8"))
        if (
            not isinstance(encoded, list)
            or len(encoded) != 64
            or any(
                not isinstance(value, int) or not 0 <= value <= 255
                for value in encoded
            )
        ):
            raise ValueError("calibration keypair must contain a JSON array of 64 bytes")
        signing_seed = bytes(encoded[:32])

    points = generate_calibration_capture(
        mounting_height_m=args.mounting_height,
        pitch_deg=args.bench_pitch,
        roll_deg=args.bench_roll,
        yaw_deg=args.bench_yaw,
        seed=args.seed,
    )
    profile = RadarAutoCalibrator(seed=args.seed).calibrate(
        points,
        mounting_height_m=args.mounting_height,
        signing_seed=signing_seed,
        signer_role="bench" if args.keypair is None else "hardware",
    )
    output = profile.write(args.output)
    print(f"profile={output}")
    print(f"profile_id={profile.profile_id}")
    print(f"pitch_deg={profile.pitch_deg:.6f}")
    print(f"roll_deg={profile.roll_deg:.6f}")
    print(f"yaw_deg={profile.yaw_deg:.6f}")
    print(f"ground_rmse_m={profile.ground_rmse_m:.6f}")
    print(f"signer_public_key={profile.signer_public_key}")
    print(f"signer_role={profile.signer_role}")
    return 0


def cmd_tokenomics(args: argparse.Namespace) -> int:
    from decimal import Decimal

    from qvet_demo.telemetry.tokenomics import simulate_tokenomics

    simulation = simulate_tokenomics(
        node_count=args.nodes,
        epochs=args.epochs,
        municipal_burn=Decimal(args.municipal_burn),
        seed=args.seed,
    )
    settlement = simulation.settlement
    print(f"nodes={len(settlement.nodes)}")
    print(f"epochs={args.epochs}")
    print(f"distributed_atomic={settlement.distributed_atomic}")
    print(f"average_reward_atomic={simulation.average_reward_atomic}")
    print(f"highest_reward_node={simulation.highest_reward_node}")
    print(f"municipal_burn_atomic={simulation.burn.tokens_burned_atomic}")
    print(f"payment_asset={simulation.burn.payment_asset}")
    for node in sorted(
        settlement.nodes, key=lambda item: item.reward_atomic, reverse=True
    )[:5]:
        print(
            f"node={node.node_id} uptime={node.uptime_score:.6f} "
            f"verified_vehicles={node.verified_vehicle_count} "
            f"reward_atomic={node.reward_atomic} status={node.challenge_status}"
        )
    return 0


def _load_signing_seed(keypair_path: Path | None, *, seed: int, domain: str) -> bytes:
    import hashlib
    import json

    if keypair_path is None:
        return hashlib.sha256(f"{domain}:{seed}".encode("utf-8")).digest()
    encoded = json.loads(keypair_path.read_text(encoding="utf-8"))
    if (
        not isinstance(encoded, list)
        or len(encoded) != 64
        or any(
            not isinstance(value, int) or not 0 <= value <= 255
            for value in encoded
        )
    ):
        raise ValueError("signing keypair must contain a JSON array of 64 bytes")
    return bytes(encoded[:32])


def cmd_preflight(args: argparse.Namespace) -> int:
    import asyncio

    from qvet_demo.cli.preflight import (
        FieldPreflightConfiguration,
        run_field_preflight,
    )

    if not args.field:
        raise ValueError("commissioning preflight requires --field")
    signing_seed = _load_signing_seed(
        args.keypair,
        seed=args.seed,
        domain="qvet-field-preflight",
    )
    report = asyncio.run(
        run_field_preflight(
            FieldPreflightConfiguration(
                output_path=args.output,
                signing_seed=signing_seed,
                simulated_sensor=bool(args.simulated_sensor),
                rpc_url=args.rpc,
                seed=args.seed,
                sensor_frequency_ghz=args.sensor_frequency,
                radar_udp_host=args.radar_udp_host,
                radar_udp_port=args.radar_udp_port,
                camera_device=args.camera_device,
            )
        )
    )
    for gate in report.gates:
        print(
            f"gate={gate.gate_id} passed={str(gate.passed).lower()} "
            f"evidence={gate.evidence_mode} detail={gate.detail}"
        )
    print(f"passed={str(report.passed).lower()}")
    print(f"field_ready={str(report.field_ready).lower()}")
    print(f"report_id={report.report_id}")
    print(f"report={args.output}")
    print(f"signer_public_key={report.signer_public_key}")
    return 0 if report.passed else 1


def cmd_stream(args: argparse.Namespace) -> int:
    import asyncio

    from qvet_demo.telemetry.stream_server import (
        DigitalTwinStreamServer,
        RadarTelemetryState,
    )

    async def run() -> None:
        radar_state = RadarTelemetryState()
        server = DigitalTwinStreamServer(
            host=args.host,
            port=args.port,
            scenario=args.scenario,
            seed=args.seed,
            rate_hz=args.rate_hz,
            radar_state=radar_state,
        )
        ingest_task: asyncio.Task[None] | None = None
        udp_source = None
        if (
            not args.simulated_sensor
            and args.radar_udp_host is not None
            and args.radar_udp_port is not None
        ):
            from qvet_demo.perception.radar.hardware_driver import (
                TiMmWavePacketDecoder,
                TiUdpPacketSource,
            )

            udp_source = TiUdpPacketSource(
                host=args.radar_udp_host,
                port=args.radar_udp_port,
            )
            await udp_source.start()
            decoder = TiMmWavePacketDecoder()

            async def ingest() -> None:
                async for packet in udp_source:
                    try:
                        decoded = decoder.decode(packet)
                    except ValueError:
                        continue
                    point_count = len(decoded.frame.points)
                    pressure = min(1.0, point_count / 96.0)
                    radar_state.update(
                        decoded.frame,
                        active_phase=(2, 6, 4, 8)[decoded.frame_number % 4],
                        corridor_pressure=pressure,
                    )

            ingest_task = asyncio.create_task(ingest())
        else:
            from qvet_demo.perception.radar.hardware_driver import (
                SyntheticRadarFrameSource,
            )

            synthetic = SyntheticRadarFrameSource(
                seed=args.seed,
                rate_hz=100,
                realtime=True,
            )

            async def ingest_simulated() -> None:
                sequence = 0
                async for frame in synthetic.frames():
                    pressure = min(1.0, len(frame.points) / 96.0)
                    radar_state.update(
                        frame,
                        active_phase=(2, 6, 4, 8)[(sequence // 800) % 4],
                        corridor_pressure=pressure,
                        source="simulated",
                    )
                    sequence += 1

            ingest_task = asyncio.create_task(ingest_simulated())
        bound_port = await server.start()
        sensor_mode = "physical-radar" if udp_source is not None else "synthetic-radar"
        print(f"stream=ws://{args.host}:{bound_port}")
        print(f"scenario={args.scenario}")
        print(f"rate_hz={args.rate_hz}")
        print(f"sensor_mode={sensor_mode}")
        try:
            await server.serve_forever()
        finally:
            if ingest_task is not None:
                ingest_task.cancel()
                try:
                    await ingest_task
                except asyncio.CancelledError:
                    pass
            if udp_source is not None:
                udp_source.close()
            await server.stop()

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("stream_stopped=true")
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
            "  python -m qvet_demo.cli.qvet hil run --hours 72 --fail-safe-check\n"
            "  python -m qvet_demo.cli.qvet calibrate --mounting-height 7.0 --auto-align --output outputs/calibration_profile.json\n"
            "  python -m qvet_demo.cli.qvet tokenomics simulate --nodes 64 --epochs 1440 --municipal-burn 500\n"
            "  python -m qvet_demo.cli.qvet preflight --field --simulated-sensor --rpc mock://localnet\n"
            "  python -m qvet_demo.cli.qvet stream --port 8765 --scenario 4x4 --simulated-sensor\n"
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
    p_sim.add_argument(
        "--recording-mode",
        action="store_true",
        help=(
            "Use a clean GUI capture mode and hold live traffic for "
            f"{RECORDING_HOLD_SECONDS} seconds"
        ),
    )
    p_sim.add_argument(
        "--plain",
        action="store_true",
        default=argparse.SUPPRESS,
        help="ASCII-only logs (may appear before or after the command)",
    )
    p_sim.set_defaults(handler=cmd_simulate)

    p_dash = sub.add_parser("dashboard", help="Launch Streamlit comparison dashboard")
    p_dash.set_defaults(handler=cmd_dashboard)

    p_rep = sub.add_parser(
        "report", help="Regenerate outputs/demo_report.md from artifacts"
    )
    p_rep.add_argument(
        "--plain",
        action="store_true",
        default=argparse.SUPPRESS,
        help="ASCII-only logs (may appear before or after the command)",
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
    p_register.add_argument(
        "--stake-amount",
        "--stake-lamports",
        dest="stake_amount",
        type=int,
        default=2_000_000,
        help="Protocol collateral in stake-mint base units",
    )
    p_register.add_argument(
        "--stake-mint",
        default=None,
        help="Configured protocol collateral mint (required for live RPC)",
    )
    p_register.add_argument(
        "--stake-token-account",
        default=None,
        help="Operator token account funding the vault (required for live RPC)",
    )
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

    p_corridor = solana_sub.add_parser(
        "commit-corridor", help="Commit one deterministic multi-node corridor root"
    )
    p_corridor.add_argument("--rpc", default="mock://localnet")
    p_corridor.add_argument("--mock", action="store_true")
    p_corridor.add_argument("--dry-run", action="store_true")
    p_corridor.add_argument(
        "--mock-ledger",
        type=Path,
        default=Path("outputs/solana_mock_ledger.json"),
    )
    p_corridor.add_argument("--nodes", type=int, required=True)
    p_corridor.add_argument(
        "--artifact",
        type=Path,
        default=Path("outputs/corridor_mesh_commitment.json"),
    )
    p_corridor.set_defaults(handler=cmd_solana)

    p_mesh = sub.add_parser("mesh", help="Run and benchmark decentralized city meshes")
    mesh_sub = p_mesh.add_subparsers(dest="mesh_command", required=True)

    p_mesh_run = mesh_sub.add_parser("run", help="Run a deterministic city mesh")
    p_mesh_run.add_argument("--nodes", type=int, default=64)
    p_mesh_run.add_argument("--topology", choices=("grid", "arterial"), default="grid")
    p_mesh_run.add_argument("--duration", type=int, default=120)
    p_mesh_run.add_argument("--seed", type=int, default=42)
    p_mesh_run.add_argument(
        "--artifact",
        type=Path,
        default=Path("outputs/corridor_mesh_commitment.json"),
    )
    p_mesh_run.set_defaults(handler=cmd_mesh)

    p_mesh_benchmark = mesh_sub.add_parser(
        "benchmark-scalability", help="Measure constant local decision latency"
    )
    p_mesh_benchmark.add_argument(
        "--nodes",
        dest="node_counts",
        type=_parse_node_counts,
        default=(16, 32, 64, 128),
    )
    p_mesh_benchmark.add_argument("--seed", type=int, default=42)
    p_mesh_benchmark.set_defaults(handler=cmd_mesh)

    p_mesh_emergency = mesh_sub.add_parser(
        "emergency-demo", help="Replay signed decentralized route preemption"
    )
    p_mesh_emergency.add_argument("--route", type=_parse_route, required=True)
    p_mesh_emergency.set_defaults(handler=cmd_mesh)

    p_hil = sub.add_parser("hil", help="Run cabinet hardware-in-the-loop checks")
    hil_sub = p_hil.add_subparsers(dest="hil_command", required=True)
    p_hil_run = hil_sub.add_parser("run", help="Run an accelerated cabinet soak test")
    p_hil_run.add_argument("--hours", type=int, default=72)
    p_hil_run.add_argument("--seed", type=int, default=42)
    p_hil_run.add_argument("--fail-safe-check", action="store_true")
    p_hil_run.set_defaults(handler=cmd_hil)

    p_calibrate = sub.add_parser(
        "calibrate", help="Generate a signed mast-arm radar calibration profile"
    )
    p_calibrate.add_argument("--mounting-height", type=float, required=True)
    p_calibrate.add_argument("--auto-align", action="store_true")
    p_calibrate.add_argument(
        "--output", type=Path, default=Path("outputs/calibration_profile.json")
    )
    p_calibrate.add_argument("--keypair", type=Path, default=None)
    p_calibrate.add_argument("--seed", type=int, default=42)
    p_calibrate.add_argument("--bench-pitch", type=float, default=-6.0)
    p_calibrate.add_argument("--bench-roll", type=float, default=1.5)
    p_calibrate.add_argument("--bench-yaw", type=float, default=9.0)
    p_calibrate.set_defaults(handler=cmd_calibrate)

    p_tokenomics = sub.add_parser(
        "tokenomics", help="Model Proof of Traffic distribution and protocol burn"
    )
    tokenomics_sub = p_tokenomics.add_subparsers(
        dest="tokenomics_command", required=True
    )
    p_tokenomics_simulate = tokenomics_sub.add_parser(
        "simulate", help="Run a deterministic daily Proof of Traffic settlement"
    )
    p_tokenomics_simulate.add_argument("--nodes", type=int, default=64)
    p_tokenomics_simulate.add_argument("--epochs", type=int, default=1440)
    p_tokenomics_simulate.add_argument("--municipal-burn", default="500")
    p_tokenomics_simulate.add_argument("--seed", type=int, default=42)
    p_tokenomics_simulate.set_defaults(handler=cmd_tokenomics)

    p_preflight = sub.add_parser(
        "preflight", help="Run a signed field commissioning readiness audit"
    )
    p_preflight.add_argument("--field", action="store_true")
    p_preflight.add_argument("--simulated-sensor", action="store_true")
    p_preflight.add_argument("--rpc", default="mock://localnet")
    p_preflight.add_argument(
        "--output", type=Path, default=Path("outputs/preflight_report.json")
    )
    p_preflight.add_argument("--keypair", type=Path, default=None)
    p_preflight.add_argument("--seed", type=int, default=42)
    p_preflight.add_argument("--sensor-frequency", type=float, default=77.0)
    p_preflight.add_argument("--radar-udp-host", default=None)
    p_preflight.add_argument("--radar-udp-port", type=int, default=None)
    p_preflight.add_argument("--camera-device", type=int, default=None)
    p_preflight.set_defaults(handler=cmd_preflight)

    p_stream = sub.add_parser(
        "stream", help="Broadcast privacy-safe digital-twin telemetry over WebSocket"
    )
    p_stream.add_argument("--host", default="127.0.0.1")
    p_stream.add_argument("--port", type=int, default=8765)
    p_stream.add_argument("--scenario", default="4x4")
    p_stream.add_argument("--rate-hz", type=int, default=10)
    p_stream.add_argument("--seed", type=int, default=42)
    p_stream.add_argument("--simulated-sensor", action="store_true")
    p_stream.add_argument("--radar-udp-host", default=None)
    p_stream.add_argument("--radar-udp-port", type=int, default=None)
    p_stream.set_defaults(handler=cmd_stream)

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
