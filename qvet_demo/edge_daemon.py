"""Long-running physical radar, decision, and cabinet safety process."""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import socket
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from time import monotonic

from qvet_demo.decision_engine.asi.hierarchical_engine import (
    HierarchicalAsiEngine,
    IntersectionDecisionInput,
)
from qvet_demo.decision_engine.coordinated_max_pressure import LaneState
from qvet_demo.integration.ntcip.gateway import NtcipControllerGateway
from qvet_demo.integration.ntcip.transport import (
    MemoryNtcipTransport,
    SnmpUdpTransport,
)
from qvet_demo.perception.radar.clustering import RadarDbscan
from qvet_demo.perception.radar.hardware_driver import (
    CanRadarDecoder,
    SocketCanRadarSource,
    SyntheticRadarFrameSource,
    TiMmWavePacketDecoder,
    TiUdpPacketSource,
)
from qvet_demo.perception.radar.models import RadarFrame
from qvet_demo.perception.radar.pipeline import RadarPerceptionPipeline
from qvet_demo.perception.radar.tracking import MultiObjectTracker


@dataclass(frozen=True, slots=True)
class EdgeDecision:
    phase_pair: tuple[int, int]
    tracked_points: int
    north_south_pressure: int
    east_west_pressure: int


def summarize_frame(frame: RadarFrame) -> EdgeDecision:
    north_south = 0
    east_west = 0
    for point in frame.points:
        x, y, _z = point.cartesian
        if abs(y) >= abs(x):
            north_south += 1
        else:
            east_west += 1
    phase_pair = (2, 6) if north_south >= east_west else (4, 8)
    return EdgeDecision(
        phase_pair=phase_pair,
        tracked_points=len(frame.points),
        north_south_pressure=north_south,
        east_west_pressure=east_west,
    )


def lane_states(frame: RadarFrame) -> dict[str, LaneState]:
    north_in = sum(
        1
        for point in frame.points
        if abs(point.cartesian[1]) >= abs(point.cartesian[0])
    )
    east_in = len(frame.points) - north_in
    return {
        "north_in": LaneState("north_in", float(north_in), 96.0),
        "north_out": LaneState("north_out", float(north_in) * 0.2, 96.0),
        "east_in": LaneState("east_in", float(east_in), 96.0),
        "east_out": LaneState("east_out", float(east_in) * 0.2, 96.0),
    }


def notify_systemd(message: str) -> None:
    endpoint = os.environ.get("NOTIFY_SOCKET")
    if not endpoint:
        return
    address = f"\0{endpoint[1:]}" if endpoint.startswith("@") else endpoint
    notifier = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        notifier.connect(address)
        notifier.sendall(message.encode("utf-8"))
    finally:
        notifier.close()


async def simulated_frames(seed: int) -> AsyncIterator[RadarFrame]:
    source = SyntheticRadarFrameSource(seed=seed, rate_hz=100, realtime=True)
    async for frame in source.frames():
        yield frame


async def udp_frames(host: str, port: int) -> AsyncIterator[RadarFrame]:
    source = TiUdpPacketSource(host=host, port=port)
    decoder = TiMmWavePacketDecoder()
    await source.start()
    try:
        async for packet in source:
            yield decoder.decode(packet).frame
    finally:
        source.close()


async def can_frames(interface: str) -> AsyncIterator[RadarFrame]:
    source = SocketCanRadarSource(interface)
    decoder = CanRadarDecoder()
    await source.start()
    try:
        async for packet in source.frames():
            for target in decoder.decode(packet):
                yield RadarFrame(
                    timestamp_us=target.timestamp_us,
                    points=(target.to_radar_point(),),
                )
    finally:
        source.close()


async def run_daemon(args: argparse.Namespace) -> int:
    transport = (
        SnmpUdpTransport(
            args.controller_host,
            port=args.controller_port,
            community=args.controller_community,
            timeout_seconds=0.25,
            seed=args.seed,
        )
        if args.controller_host
        else MemoryNtcipTransport()
    )
    gateway = NtcipControllerGateway(transport)
    engine = HierarchicalAsiEngine(node_id=args.node_id, seed=args.seed)
    perception = RadarPerceptionPipeline(RadarDbscan(), MultiObjectTracker())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signal_name, stop.set)
        except NotImplementedError:
            signal.signal(signal_name, lambda _signum, _frame: stop.set())

    if args.sensor_mode == "udp":
        frames = udp_frames(args.radar_udp_host, args.radar_udp_port)
    elif args.sensor_mode == "can":
        frames = can_frames(args.can_interface)
    else:
        frames = simulated_frames(args.seed)

    notify_systemd("READY=1\nSTATUS=QVET edge control loop active")
    gateway.start((2, 6), now=monotonic())
    last_notify_at = 0.0
    current_phase = 2
    phase_started_at = monotonic()
    try:
        async for frame in frames:
            now = monotonic()
            now_ms = round(now * 1_000)
            perception_result = perception.process(frame)
            summary = summarize_frame(frame)
            mean_radar_speed = (
                sum(abs(cluster.radial_velocity_mps) for cluster in perception_result.clusters)
                / len(perception_result.clusters)
                if perception_result.clusters
                else 0.0
            )
            decision = engine.decide(
                IntersectionDecisionInput(
                    now_ms=now_ms,
                    last_heartbeat_ms=now_ms,
                    current_phase=current_phase,
                    phase_elapsed_seconds=now - phase_started_at,
                    lanes=lane_states(frame),
                    radar_velocity_mps=mean_radar_speed,
                )
            )
            gateway.heartbeat(now=now)
            requested_pair = (
                (2, 6) if decision.selected_phase == 2 else (4, 8)
            )
            gateway.request_phase_pair(
                requested_pair,
                now=now,
                approach_speed_mps=mean_radar_speed,
            )
            previous_pair = gateway.state.active_phases
            state = gateway.tick(now=now)
            if state.active_phases != previous_pair:
                phase_started_at = now
            current_phase = 2 if state.active_phases == (2, 6) else 4
            if now - last_notify_at >= 0.25:
                notify_systemd(
                    "WATCHDOG=1\nSTATUS="
                    f"tracking {summary.tracked_points} radar returns and "
                    f"{len(perception_result.tracks)} edge tracks, "
                    f"phases {state.active_phases[0]}+{state.active_phases[1]}"
                )
                last_notify_at = now
            if stop.is_set():
                break
    finally:
        gateway.release_to_local_control(now=monotonic())
        notify_systemd("STOPPING=1\nSTATUS=Cabinet outputs released to local control")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the QVET industrial edge daemon")
    parser.add_argument(
        "--sensor-mode",
        choices=("simulated", "udp", "can"),
        default=os.environ.get("QVET_SENSOR_MODE", "simulated"),
    )
    parser.add_argument(
        "--radar-udp-host",
        default=os.environ.get("QVET_RADAR_UDP_HOST", "0.0.0.0"),
    )
    parser.add_argument(
        "--radar-udp-port",
        type=int,
        default=int(os.environ.get("QVET_RADAR_UDP_PORT", "4098")),
    )
    parser.add_argument(
        "--can-interface",
        default=os.environ.get("QVET_CAN_INTERFACE", "can0"),
    )
    parser.add_argument(
        "--controller-host",
        default=os.environ.get("QVET_CONTROLLER_HOST"),
    )
    parser.add_argument(
        "--controller-port",
        type=int,
        default=int(os.environ.get("QVET_CONTROLLER_PORT", "161")),
    )
    parser.add_argument(
        "--controller-community",
        default=os.environ.get("QVET_CONTROLLER_COMMUNITY", "public"),
    )
    parser.add_argument(
        "--node-id",
        default=os.environ.get("QVET_NODE_ID", "QVET-NODE-EDGE-001"),
    )
    parser.add_argument("--seed", type=int, default=42)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(run_daemon(args))


if __name__ == "__main__":
    raise SystemExit(main())
