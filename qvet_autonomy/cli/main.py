"""QVET Autonomy capture, replay, and product-track CLI."""

from __future__ import annotations

import argparse
import json
import platform
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from qvet_autonomy import __version__
from qvet_autonomy.adapters.geojson_export import (
    load_world_tile,
    world_tile_to_geojson,
    write_geojson,
)
from qvet_autonomy.adapters.ros_radar import export_mcap_to_ros, write_ros_export
from qvet_autonomy.behavior.extractor import (
    behavior_event_counts,
    extract_behavior,
    write_behavior_extraction,
)
from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.demo.bundle import build_demo_bundle, write_demo_bundle
from qvet_autonomy.freshness.decay import (
    DEFAULT_HALF_LIFE_SECONDS,
    freshness_gain,
)
from qvet_autonomy.ingest.boreas import ingest_boreas_session
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.missions.manager import (
    generate_mapping_mission,
    load_mapping_mission,
    write_mapping_mission,
)
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader
from qvet_autonomy.rewards.quoter import (
    load_reward_quote,
    quote_reward,
    write_reward_quote,
)
from qvet_autonomy.rewards.settlement import (
    create_mock_settlement_receipt,
    write_settlement_receipt,
)
from qvet_autonomy.workflow import (
    AutonomyWorkflowStore,
    HttpSolanaRpcTransport,
    ReconciliationPolicy,
    SettlementReconciler,
    run_deterministic_workflow,
    write_workflow_execution,
)
from qvet_autonomy.world.tile_builder import (
    build_world_tile,
    world_tile_summary,
    write_world_tile,
)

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

SAMPLE_MISSION_VALID_FROM_NS = 1_800_000_000_000_000_000
SAMPLE_MISSION_VALID_UNTIL_NS = 1_802_592_000_000_000_000
SAMPLE_MISSION_CELL = "tile:enu:41.715100:44.827100"
DEFAULT_MISSION_OUTPUT = "outputs/autonomy/sample_mission.json"
DEFAULT_REWARD_OUTPUT = "outputs/autonomy/sample_reward_quote.json"
DEFAULT_SETTLEMENT_OUTPUT = "outputs/autonomy/sample_settlement_receipt.json"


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
    replay.add_argument("--json", action="store_true", help="Emit the summary as JSON")
    ingest_boreas_parser = subcommands.add_parser(
        "ingest-boreas",
        help="Convert a Boreas radar and Applanix sequence into QVET MCAP",
    )
    ingest_boreas_parser.add_argument(
        "--input", required=True, help="Boreas sequence directory"
    )
    ingest_boreas_parser.add_argument(
        "--output", required=True, help="Destination .mcap path"
    )
    ingest_boreas_parser.add_argument(
        "--power-threshold",
        type=float,
        default=0.35,
        help="Normalized Navtech power threshold within [0, 1]",
    )
    ingest_boreas_parser.add_argument(
        "--max-detections",
        type=int,
        default=4096,
        help="Maximum retained detections per radar frame",
    )
    ingest_boreas_parser.add_argument(
        "--json", action="store_true", help="Emit ingestion summary as JSON"
    )
    build_world = subcommands.add_parser(
        "build-world", help="Build a deterministic WorldGraph tile from MCAP"
    )
    build_world.add_argument("--input", required=True, help="Source .mcap path")
    build_world.add_argument("--output", required=True, help="Destination tile JSON")
    build_world.add_argument(
        "--json", action="store_true", help="Emit the tile summary as JSON"
    )
    extract_behavior_parser = subcommands.add_parser(
        "extract-behavior",
        help="Extract behavior events and spatial profiles from MCAP",
    )
    extract_behavior_parser.add_argument(
        "--input", required=True, help="Source .mcap path"
    )
    extract_behavior_parser.add_argument(
        "--output", required=True, help="Destination behavior JSON"
    )
    extract_behavior_parser.add_argument(
        "--json", action="store_true", help="Emit event counts as JSON"
    )
    dispatch_mission = subcommands.add_parser(
        "dispatch-mission", help="Create a customer-funded mapping mission"
    )
    dispatch_mission.add_argument(
        "--output", default=DEFAULT_MISSION_OUTPUT, help="Destination mission JSON"
    )
    dispatch_mission.add_argument(
        "--campaign-id", default="campaign-qvet-autonomy-demo"
    )
    dispatch_mission.add_argument(
        "--cell",
        action="append",
        dest="cells",
        help="Target H3 or grid cell; repeat for multiple cells",
    )
    dispatch_mission.add_argument(
        "--valid-from-ns", type=int, default=SAMPLE_MISSION_VALID_FROM_NS
    )
    dispatch_mission.add_argument(
        "--valid-until-ns", type=int, default=SAMPLE_MISSION_VALID_UNTIL_NS
    )
    dispatch_mission.add_argument("--minimum-quality", type=float, default=0.8)
    dispatch_mission.add_argument("--budget-atomic", type=int, default=50_000_000)
    dispatch_mission.add_argument("--max-bounty-atomic", type=int, default=2_500_000)
    dispatch_mission.add_argument(
        "--json", action="store_true", help="Emit the mission as JSON"
    )
    quote_reward_parser = subcommands.add_parser(
        "quote-reward", help="Quote a deterministic reward for an MCAP contribution"
    )
    quote_reward_parser.add_argument("--input", required=True, help="Source .mcap path")
    quote_reward_parser.add_argument("--mission", required=True, help="Mission JSON")
    quote_reward_parser.add_argument(
        "--output", default=DEFAULT_REWARD_OUTPUT, help="Destination reward quote JSON"
    )
    quote_reward_parser.add_argument(
        "--base-bounty-atomic",
        type=int,
        default=None,
        help="Atomic USDC base bounty; defaults to the mission maximum",
    )
    quote_reward_parser.add_argument(
        "--last-observed-ns",
        type=int,
        default=None,
        help="Prior useful observation time for freshness gain",
    )
    quote_reward_parser.add_argument(
        "--json", action="store_true", help="Emit the quote summary as JSON"
    )
    settle_reward_parser = subcommands.add_parser(
        "settle-reward", help="Settle an approved reward quote through Solana"
    )
    settle_reward_parser.add_argument(
        "--quote", required=True, help="Reward quote JSON"
    )
    settle_reward_parser.add_argument(
        "--campaign-id",
        required=True,
        help="Campaign identifier that owns the reward quote",
    )
    settle_reward_parser.add_argument(
        "--keypair",
        default="offline-settlement-authority.json",
        help="Legacy mock identity label; no file is read",
    )
    settle_reward_parser.add_argument(
        "--rpc", default="mock://localnet", help="Mock network identity"
    )
    settle_reward_parser.add_argument(
        "--mock", action="store_true", help="Use deterministic local settlement"
    )
    settle_reward_parser.add_argument(
        "--output",
        default=DEFAULT_SETTLEMENT_OUTPUT,
        help="Destination settlement receipt JSON",
    )
    settle_reward_parser.add_argument(
        "--json", action="store_true", help="Emit the settlement receipt as JSON"
    )
    export_ros_parser = subcommands.add_parser(
        "export-ros", help="Export MCAP radar observations as ROS 2 radar_msgs JSON"
    )
    export_ros_parser.add_argument("--input", required=True, help="Source .mcap path")
    export_ros_parser.add_argument("--output", required=True, help="Destination JSON")
    export_geojson_parser = subcommands.add_parser(
        "export-geojson", help="Export a WorldTileV1 as WGS84 GeoJSON"
    )
    export_geojson_parser.add_argument(
        "--input-tile", required=True, help="Source WorldTileV1 JSON"
    )
    demo_bundle_parser = subcommands.add_parser(
        "demo-bundle", help="Export the canonical end-to-end web demo artifact"
    )
    demo_bundle_parser.add_argument("--input", required=True, help="Source .mcap path")
    demo_bundle_parser.add_argument(
        "--output", required=True, help="Destination demo bundle JSON"
    )
    run_workflow_parser = subcommands.add_parser(
        "run-workflow",
        help="Run and persist the deterministic autonomy product workflow",
    )
    run_workflow_parser.add_argument("--input", required=True, help="Source .mcap path")
    run_workflow_parser.add_argument(
        "--state-db", required=True, help="Persistent SQLite workflow state"
    )
    run_workflow_parser.add_argument(
        "--output", required=True, help="Destination workflow execution JSON"
    )
    run_workflow_parser.add_argument(
        "--keypair",
        default="offline-settlement-authority.json",
        help="Deterministic local settlement identity",
    )
    run_workflow_parser.add_argument(
        "--rpc", default="mock://localnet", help="Solana JSON-RPC URL"
    )
    workflow_status_parser = subcommands.add_parser(
        "workflow-status", help="Read a persisted autonomy campaign workflow"
    )
    workflow_status_parser.add_argument(
        "--state-db", required=True, help="Persistent SQLite workflow state"
    )
    workflow_status_parser.add_argument(
        "--campaign-id", required=True, help="Campaign identifier"
    )
    reconcile_parser = subcommands.add_parser(
        "reconcile-settlements",
        help="Reconcile one bounded batch of submitted Solana settlements",
    )
    reconcile_parser.add_argument(
        "--state-db", required=True, help="Persistent SQLite workflow state"
    )
    reconcile_parser.add_argument(
        "--rpc-url", required=True, help="Solana JSON-RPC HTTP endpoint"
    )
    reconcile_parser.add_argument(
        "--worker-id", required=True, help="Stable worker instance identifier"
    )
    reconcile_parser.add_argument(
        "--batch-size", type=int, default=50, help="Maximum attempts per run"
    )
    reconcile_parser.add_argument(
        "--rpc-timeout-seconds",
        type=float,
        default=10.0,
        help="Per-request RPC timeout",
    )
    export_geojson_parser.add_argument(
        "--output", required=True, help="Destination GeoJSON"
    )
    export_geojson_parser.add_argument(
        "--origin-alt-m",
        type=float,
        default=0.0,
        help="WGS84 altitude for the local ENU origin",
    )
    subcommands.add_parser(
        "missions", help="Reserved; use dispatch-mission to create a mission"
    )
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
                    "registered_adapters": [
                        "qvet_radar_v1",
                        "ros2_radar_msgs_v1",
                        "geojson_world_tile_v1",
                    ],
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
    if command == "ingest-boreas":
        input_path = _string_argument(args, "input")
        output_path = _string_argument(args, "output")
        power_threshold = _float_argument(args, "power_threshold")
        max_detections = _integer_argument(args, "max_detections")
        try:
            result = ingest_boreas_session(
                input_path,
                output_path,
                power_threshold=power_threshold,
                max_detections_per_frame=max_detections,
            )
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        summary = {
            "output": str(result.output_path),
            "session_id": result.session_id,
            "source_license": result.source_license,
            "source_attribution": result.source_attribution,
            "radar_frames": result.radar_frames,
            "radar_detections": result.radar_detections,
            "pose_samples": result.pose_samples,
            "imu_samples": result.imu_samples,
        }
        if bool(getattr(args, "json", False)):
            print(json.dumps(summary, sort_keys=True))
        else:
            print(f"Session: {result.session_id}")
            print(f"Radar frames: {result.radar_frames}")
            print(f"Radar detections: {result.radar_detections}")
            print(f"Pose samples: {result.pose_samples}")
            print(f"IMU samples: {result.imu_samples}")
            print(f"License: {result.source_license}")
            print(f"Attribution: {result.source_attribution}")
            print(f"Output: {result.output_path}")
        return 0
    if command == "build-world":
        input_path = _string_argument(args, "input")
        output_path = _string_argument(args, "output")
        try:
            tile = build_world_tile(input_path)
            write_world_tile(tile, output_path)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        summary = world_tile_summary(tile)
        if bool(getattr(args, "json", False)):
            print(json.dumps(summary, sort_keys=True))
        else:
            print(f"Tile: {tile.tile_id}")
            print(f"Features: {len(tile.features)}")
            print(f"Freshness: {tile.freshness_score:.3f}")
            print(
                "Observation window: "
                f"{tile.observation_from_ns} to {tile.observation_to_ns} ns"
            )
            print(f"Output: {output_path}")
        return 0
    if command == "extract-behavior":
        input_path = _string_argument(args, "input")
        output_path = _string_argument(args, "output")
        try:
            extraction = extract_behavior(input_path)
            write_behavior_extraction(extraction, output_path)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        counts = behavior_event_counts(extraction.events)
        if bool(getattr(args, "json", False)):
            print(json.dumps(counts, sort_keys=True))
        else:
            print(f"STOP: {counts['STOP']}")
            print(f"ACCELERATE: {counts['ACCELERATE']}")
            print(f"DECELERATE: {counts['DECELERATE']}")
            print(f"TURN: {counts['TURN']}")
            print(f"Profiles: {len(extraction.profiles)}")
            print(f"Output: {output_path}")
        return 0
    if command == "dispatch-mission":
        output_path = _string_argument(args, "output")
        campaign_id = _string_argument(args, "campaign_id")
        cells = _string_list_argument(args, "cells") or (SAMPLE_MISSION_CELL,)
        valid_from_ns = _integer_argument(args, "valid_from_ns")
        valid_until_ns = _integer_argument(args, "valid_until_ns")
        minimum_quality = _float_argument(args, "minimum_quality")
        budget_atomic = _integer_argument(args, "budget_atomic")
        max_bounty_atomic = _integer_argument(args, "max_bounty_atomic")
        try:
            mission = generate_mapping_mission(
                campaign_id=campaign_id,
                target_cells=cells,
                valid_from_ns=valid_from_ns,
                valid_until_ns=valid_until_ns,
                minimum_quality=minimum_quality,
                budget_atomic=budget_atomic,
                max_bounty_atomic=max_bounty_atomic,
                created_at_ns=max(0, valid_from_ns - 86_400_000_000_000),
            )
            write_mapping_mission(mission, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        if bool(getattr(args, "json", False)):
            print(mission.to_json())
        else:
            print(f"Mission: {mission.mission_id}")
            print(f"Campaign: {mission.campaign_id}")
            print(f"Cells: {len(mission.target_h3_cells)}")
            print(f"Budget atomic: {mission.budget_atomic}")
            print(f"Maximum bounty atomic: {mission.max_bounty_atomic}")
            print(f"Output: {output_path}")
        return 0
    if command == "quote-reward":
        input_path = _string_argument(args, "input")
        mission_path = _string_argument(args, "mission")
        output_path = _string_argument(args, "output")
        try:
            mission = load_mapping_mission(mission_path)
            session_events, session_id, chunk_ids = _session_lineage(input_path)
            tile = build_world_tile(input_path)
            coverage_score = sum(
                target == tile.tile_id for target in mission.target_h3_cells
            ) / len(mission.target_h3_cells)
            last_observed_ns = _optional_integer_argument(args, "last_observed_ns")
            if last_observed_ns is None:
                half_life_ns = int(DEFAULT_HALF_LIFE_SECONDS * 1_000_000_000)
                last_observed_ns = max(0, mission.valid_from_ns - half_life_ns)
            current_time_ns = session_events[-1].log_time_ns
            gain = freshness_gain(current_time_ns, last_observed_ns)
            freshness_multiplier = round(0.5 + 1.5 * gain, 12)
            base_bounty = _optional_integer_argument(args, "base_bounty_atomic")
            quote = quote_reward(
                mission=mission,
                session_id=session_id,
                chunk_ids=chunk_ids,
                coverage_score=coverage_score,
                quality_score=tile.confidence,
                freshness_multiplier=freshness_multiplier,
                base_bounty_atomic=(
                    mission.max_bounty_atomic if base_bounty is None else base_bounty
                ),
                created_at_ns=current_time_ns,
            )
            write_reward_quote(quote, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        summary = {
            "reward_quote_id": quote.reward_quote_id,
            "mission_id": quote.mission_id,
            "session_id": quote.session_id,
            "amount_atomic": quote.amount_atomic,
            "coverage_score": quote.coverage_score,
            "quality_score": quote.quality_score,
            "freshness_gain": gain,
            "freshness_multiplier": quote.freshness_multiplier,
        }
        if bool(getattr(args, "json", False)):
            print(json.dumps(summary, sort_keys=True))
        else:
            print(f"Reward quote: {quote.reward_quote_id}")
            print(f"Mission: {quote.mission_id}")
            print(f"Session: {quote.session_id}")
            print(f"Amount atomic: {quote.amount_atomic}")
            print(f"Coverage score: {quote.coverage_score:.3f}")
            print(f"Quality score: {quote.quality_score:.3f}")
            print(f"Freshness gain: {gain:.3f}")
            print(f"Output: {output_path}")
        return 0
    if command == "settle-reward":
        quote_path = _string_argument(args, "quote")
        campaign_id = _string_argument(args, "campaign_id")
        keypair_path = _string_argument(args, "keypair")
        rpc_url = _string_argument(args, "rpc")
        output_path = _string_argument(args, "output")
        if not bool(getattr(args, "mock", False)):
            parser.error(
                "settle-reward requires --mock for local deterministic execution"
            )
        try:
            quote = load_reward_quote(quote_path)
            receipt = create_mock_settlement_receipt(
                quote=quote,
                campaign_id=campaign_id,
                keypair_path=keypair_path,
                rpc_url=rpc_url,
            )
            write_settlement_receipt(receipt, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        if bool(getattr(args, "json", False)):
            print(receipt.to_json())
        else:
            print(f"Settlement: {receipt.settlement_id}")
            print(f"Status: {receipt.confirmation_status}")
            print(f"Amount atomic: {receipt.amount_atomic}")
            print(f"Transaction signature: {receipt.transaction_signature}")
            print(f"Slot: {receipt.slot}")
            print(f"Output: {output_path}")
        return 0
    if command == "export-ros":
        input_path = _string_argument(args, "input")
        output_path = _string_argument(args, "output")
        try:
            payload = export_mcap_to_ros(input_path)
            write_ros_export(payload, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        scans = payload.get("scans")
        tracks = payload.get("tracks")
        scan_count = len(scans) if isinstance(scans, list) else 0
        track_count = 0
        if isinstance(tracks, list):
            for message in tracks:
                if isinstance(message, dict):
                    message_tracks = message.get("tracks")
                    if isinstance(message_tracks, list):
                        track_count += len(message_tracks)
        print(f"ROS RadarScan messages: {scan_count}")
        print(f"ROS RadarTrack messages: {track_count}")
        print(f"Output: {output_path}")
        return 0
    if command == "export-geojson":
        input_path = _string_argument(args, "input_tile")
        output_path = _string_argument(args, "output")
        reference_alt_m = _float_argument(args, "origin_alt_m")
        try:
            tile = load_world_tile(input_path)
            payload = world_tile_to_geojson(
                tile,
                reference_alt_m=reference_alt_m,
            )
            write_geojson(payload, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        features = payload.get("features")
        feature_count = len(features) if isinstance(features, list) else 0
        print(f"Tile: {tile.tile_id}")
        print(f"GeoJSON features: {feature_count}")
        print(f"Output: {output_path}")
        return 0
    if command == "demo-bundle":
        input_path = _string_argument(args, "input")
        output_path = _string_argument(args, "output")
        try:
            bundle = build_demo_bundle(input_path)
            write_demo_bundle(bundle, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        session = bundle["session_metadata"]
        target = bundle["target_h3_cell"]
        reward = bundle["mission_and_reward"]
        if (
            not isinstance(session, dict)
            or not isinstance(target, dict)
            or not isinstance(reward, dict)
        ):
            raise RuntimeError("demo bundle summary fields must be objects")
        print(
            json.dumps(
                {
                    "output": output_path,
                    "session_id": session["session_id"],
                    "mcap_sha256": session["mcap_sha256"],
                    "target_h3_cell": target["index"],
                    "bundle_payload_sha256": bundle["bundle_payload_sha256"],
                },
                sort_keys=True,
            )
        )
        return 0
    if command == "run-workflow":
        input_path = _string_argument(args, "input")
        state_path = _string_argument(args, "state_db")
        output_path = _string_argument(args, "output")
        keypair_path = _string_argument(args, "keypair")
        rpc_url = _string_argument(args, "rpc")
        try:
            execution = run_deterministic_workflow(
                input_path=input_path,
                state_path=state_path,
                keypair_path=keypair_path,
                rpc_url=rpc_url,
            )
            write_workflow_execution(execution, output_path)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print(canonical_json(execution.to_dict()))
        return 0
    if command == "workflow-status":
        state_path = _string_argument(args, "state_db")
        campaign_id = _string_argument(args, "campaign_id")
        try:
            with AutonomyWorkflowStore(state_path) as store:
                snapshot = store.snapshot(campaign_id)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print(canonical_json(snapshot.to_dict()))
        return 0
    if command == "reconcile-settlements":
        state_path = _string_argument(args, "state_db")
        rpc_url = _string_argument(args, "rpc_url")
        worker_id = _string_argument(args, "worker_id")
        batch_size = _integer_argument(args, "batch_size")
        rpc_timeout_seconds = _float_argument(args, "rpc_timeout_seconds")
        try:
            rpc = HttpSolanaRpcTransport(rpc_url, timeout_seconds=rpc_timeout_seconds)
            with AutonomyWorkflowStore(state_path) as store:
                result = SettlementReconciler(
                    store=store,
                    rpc=rpc,
                    worker_id=worker_id,
                    policy=ReconciliationPolicy(batch_size=batch_size),
                ).reconcile_batch(now_ns=time.time_ns())
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print(
            canonical_json(
                {
                    "scanned": result.scanned,
                    "finalized": result.finalized,
                    "pending": result.pending,
                    "failed": result.failed,
                    "rpc_errors": result.rpc_errors,
                }
            )
        )
        return 0
    phases = {"missions": 5}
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


def _optional_integer_argument(namespace: argparse.Namespace, name: str) -> int | None:
    value = getattr(namespace, name, None)
    if value is None:
        return None
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    return value


def _string_list_argument(namespace: argparse.Namespace, name: str) -> tuple[str, ...]:
    value = getattr(namespace, name, None)
    if value is None:
        return ()
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item for item in value
    ):
        raise TypeError(f"{name} must contain non-empty strings")
    return tuple(value)


def _session_lineage(
    input_path: str,
) -> tuple[tuple[SessionEvent, ...], str, tuple[str, ...]]:
    events = tuple(SessionReader(input_path).iter_events())
    if not events:
        raise ValueError("reward quoting requires a non-empty session")
    configs = tuple(event for event in events if event.topic == "/qvet/device_config")
    if len(configs) != 1:
        raise ValueError("session must contain exactly one device configuration")
    config = configs[0].payload
    session_id = _payload_string(config, "session_id")
    chunks = events_to_observation_chunks(
        events,
        session_id=session_id,
        sensor_config_hash=_payload_string(config, "sensor_config_hash"),
        firmware_version=_payload_string(config, "firmware_version"),
    )
    return events, session_id, tuple(chunk.chunk_id for chunk in chunks)


def _payload_string(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
