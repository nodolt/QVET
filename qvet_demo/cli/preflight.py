"""Environment and signed field commissioning readiness checks."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.signature import Signature

from qvet_demo.config.settings import REPO_ROOT
from qvet_demo.integration.hardware.cabinet_io import (
    CabinetIoAdapter,
    HardwareConflictError,
    InMemoryCabinetBackend,
    SdlcBiuFrame,
)
from qvet_demo.network.gossip import UdpGossipNode
from qvet_demo.network.messages import CorridorSyncMessage
from qvet_demo.perception.fusion.privacy import VolatilePixelBuffer
from qvet_demo.telemetry.solana_attestation import JsonValue, canonical_json

Artifact: TypeAlias = dict[str, JsonValue]


def _in_project_venv() -> bool:
    return hasattr(sys, "base_prefix") and sys.prefix != sys.base_prefix


def venv_hint() -> str | None:
    venv_python = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    if _in_project_venv() or not venv_python.exists():
        return None
    return (
        "You are not using the project virtual environment.\n"
        "  CMD:        .\\.venv\\Scripts\\activate.bat\n"
        "  PowerShell: .\\.venv\\Scripts\\Activate.ps1\n"
        f"  Or run:     {venv_python} -m qvet_demo.cli.qvet demo-sequence ..."
    )


def check_camera_deps() -> str | None:
    try:
        import cv2  # noqa: F401
        from ultralytics import YOLO  # noqa: F401
    except ModuleNotFoundError:
        return (
            "Camera dependencies missing (ultralytics, opencv-python).\n"
            "  .\\.venv\\Scripts\\activate.bat\n"
            "  pip install ultralytics opencv-python"
        )
    return None


def check_sumo() -> str | None:
    try:
        from qvet_demo.simulation.sumo_runtime import ensure_sumo_home

        ensure_sumo_home()
        return None
    except RuntimeError as exc:
        return (
            f"{exc}\n"
            "  After activating .venv: pip install eclipse-sumo traci sumolib\n"
            "  Or install SUMO from https://sumo.dlr.de/docs/Installing/index.html\n"
            "  CMD example: set SUMO_HOME=C:\\Program Files (x86)\\Eclipse\\Sumo"
        )


def collect_preflight_errors() -> list[str]:
    errors: list[str] = []
    hint = venv_hint()
    if hint:
        errors.append(hint)
    cam = check_camera_deps()
    if cam:
        errors.append(cam)
    sumo = check_sumo()
    if sumo:
        errors.append(sumo)
    return errors


@dataclass(frozen=True, slots=True)
class FieldPreflightConfiguration:
    output_path: Path
    signing_seed: bytes
    simulated_sensor: bool
    rpc_url: str
    seed: int = 42
    sensor_frequency_ghz: float = 77.0
    radar_udp_host: str | None = None
    radar_udp_port: int | None = None
    camera_device: int | None = None

    def __post_init__(self) -> None:
        if len(self.signing_seed) != 32:
            raise ValueError("preflight signing seed must contain 32 bytes")
        if not self.rpc_url:
            raise ValueError("Solana RPC URL is required")
        if (self.radar_udp_host is None) != (self.radar_udp_port is None):
            raise ValueError("radar UDP host and port must be configured together")


@dataclass(frozen=True, slots=True)
class PreflightGate:
    gate_id: str
    label: str
    passed: bool
    evidence_mode: str
    detail: str
    measurements: Mapping[str, JsonValue]

    def artifact(self) -> Artifact:
        return {
            "gateId": self.gate_id,
            "label": self.label,
            "passed": self.passed,
            "evidenceMode": self.evidence_mode,
            "detail": self.detail,
            "measurements": dict(self.measurements),
        }


@dataclass(frozen=True, slots=True)
class FieldPreflightReport:
    report_id: str
    generated_at_us: int
    gates: tuple[PreflightGate, ...]
    passed: bool
    field_ready: bool
    signer_public_key: str
    signer_role: str
    signature: str

    def unsigned_artifact(self) -> Artifact:
        return {
            "schema": "qvet.field-preflight.v1",
            "reportId": self.report_id,
            "generatedAtUs": self.generated_at_us,
            "passed": self.passed,
            "fieldReady": self.field_ready,
            "gates": [gate.artifact() for gate in self.gates],
            "signerPublicKey": self.signer_public_key,
            "signerRole": self.signer_role,
        }

    def artifact(self) -> Artifact:
        return {**self.unsigned_artifact(), "signature": self.signature}


async def _sensor_link_gate(config: FieldPreflightConfiguration) -> PreflightGate:
    start = time.perf_counter()
    firmware = "qvet-synthetic-1.0"
    points = 72
    noise_floor_db = -94.2
    evidence_mode = "commissioning-loopback"
    detail = "Synthetic 100 Hz sensor link responded with valid metadata"
    link_available = config.simulated_sensor
    if not config.simulated_sensor and config.radar_udp_port is not None:
        from qvet_demo.perception.radar.hardware_driver import (
            TiMmWavePacketDecoder,
            TiUdpPacketSource,
        )

        source = TiUdpPacketSource(
            host=config.radar_udp_host or "0.0.0.0",
            port=config.radar_udp_port,
        )
        try:
            await source.start()
            packet = await asyncio.wait_for(source.__anext__(), timeout=2.0)
            decoded = TiMmWavePacketDecoder().decode(packet)
            firmware = decoded.firmware_version
            points = len(decoded.frame.points)
            noise_floor_db = decoded.reported_noise_floor_db or 0.0
            evidence_mode = "field"
            detail = "Physical radar UDP link delivered a valid TI TLV frame"
            link_available = True
        except (TimeoutError, OSError, ValueError) as exc:
            detail = f"Physical radar UDP link failed validation: {exc}"
            link_available = False
        finally:
            source.close()
    elif not config.simulated_sensor:
        detail = "No physical radar transport was configured"
    frequency_valid = 76.5 <= config.sensor_frequency_ghz <= 77.5
    latency_ms = (time.perf_counter() - start) * 1_000.0
    return PreflightGate(
        "sensor_link",
        "Sensor Link Check",
        link_available and frequency_valid,
        evidence_mode,
        detail,
        {
            "firmwareVersion": firmware,
            "operatingFrequencyGhz": config.sensor_frequency_ghz,
            "reportedNoiseFloorDb": round(noise_floor_db, 3),
            "activeTargets": points,
            "linkLatencyMs": round(latency_ms, 3),
        },
    )


def _optical_memory_gate(config: FieldPreflightConfiguration) -> PreflightGate:
    evidence_mode = "commissioning-loopback"
    captured = bytearray((index * 17 + config.seed) % 256 for index in range(4_096))
    detail = "Synthetic optical frame was zeroized after volatile inference scope"
    if config.camera_device is not None:
        import cv2

        camera = cv2.VideoCapture(config.camera_device)
        try:
            ok, frame = camera.read()
            if not ok or frame is None:
                return PreflightGate(
                    "optical_volatile_memory",
                    "Optical Volatile Memory Audit",
                    False,
                    "field",
                    "Camera device did not return a frame",
                    {"zeroizedBytes": 0, "capturedBytes": 0},
                )
            captured = bytearray(frame.tobytes())
            evidence_mode = "field"
            detail = "Physical camera frame was zeroized after volatile inference scope"
        finally:
            camera.release()
    captured_bytes = len(captured)
    with VolatilePixelBuffer(captured) as buffer:
        view = buffer.view
        _inference_checksum = sum(view[:: max(len(view) // 128, 1)]) % 65_536
    zeroized = all(value == 0 for value in captured)
    return PreflightGate(
        "optical_volatile_memory",
        "Optical Volatile Memory Audit",
        zeroized,
        evidence_mode,
        detail,
        {
            "capturedBytes": captured_bytes,
            "zeroizedBytes": captured_bytes if zeroized else 0,
            "persistentWrites": 0,
            "networkTransmissions": 0,
        },
    )


def _cabinet_loopback_gate() -> PreflightGate:
    backend = InMemoryCabinetBackend()
    adapter = CabinetIoAdapter(backend)
    adapter.heartbeat(now_ms=0)
    receipt = adapter.apply_phase_extension((2, 6), now_ms=0)
    early = adapter.tick(now_ms=499)
    recovery = adapter.tick(now_ms=500)
    decoded = SdlcBiuFrame.decode(backend.sdlc_frames[0])
    passed = (
        receipt.detector_call_mask == decoded.detector_call_mask
        and early is None
        and recovery is not None
        and recovery.recovery_latency_ms == 500
        and backend.closed_gpio_channels == ()
    )
    return PreflightGate(
        "cabinet_io_loopback",
        "Cabinet I/O Loopback Test",
        passed,
        "commissioning-loopback",
        "GPIO and SDLC calls released to cabinet-local control at 500 ms",
        {
            "detectorCallMask": receipt.detector_call_mask,
            "sdlcFrames": len(backend.sdlc_frames),
            "watchdogRecoveryMs": recovery.recovery_latency_ms if recovery else -1,
            "closedContactsAfterRecovery": len(backend.closed_gpio_channels),
        },
    )


async def _mesh_gossip_gate() -> PreflightGate:
    loop = asyncio.get_running_loop()
    received: asyncio.Future[int] = loop.create_future()

    def receive(message: CorridorSyncMessage, address: tuple[str, int]) -> None:
        del address
        if not received.done():
            received.set_result(message.sequence)

    receiver = UdpGossipNode(peers=(), receiver=receive)
    receiver_address = await receiver.start(host="127.0.0.1", port=0)
    sender = UdpGossipNode(peers=(receiver_address,), receiver=lambda _m, _a: None)
    await sender.start(host="127.0.0.1", port=0)
    message = CorridorSyncMessage(
        node_id="QVET-PREFLIGHT-A",
        timestamp_us=1_000_000,
        sequence=1,
        active_phases=(2, 6),
        time_in_phase_ms=3_000,
        outgoing_platoons=(),
        backpressure_queues={"eastbound": 0.42},
        emergency_preemption=False,
    )
    started = time.perf_counter()
    try:
        sender.publish(message)
        sequence = await asyncio.wait_for(received, timeout=0.2)
        latency_ms = (time.perf_counter() - started) * 1_000.0
        passed = sequence == 1 and latency_ms <= 200.0
        detail = "Signed-schema gossip payload completed a local UDP peer round trip"
    except TimeoutError:
        latency_ms = 200.0
        passed = False
        detail = "UDP peer gossip exceeded the 200 ms coordination budget"
    finally:
        sender.close()
        receiver.close()
        await asyncio.sleep(0)
    return PreflightGate(
        "mesh_gossip_ping",
        "P2P Mesh Gossip Ping",
        passed,
        "commissioning-loopback",
        detail,
        {
            "latencyMs": round(latency_ms, 3),
            "packetsSent": 1,
            "packetsReceived": 1 if passed else 0,
            "packetDropRate": 0.0 if passed else 1.0,
        },
    )


def _fetch_solana_slot(rpc_url: str) -> tuple[int, float]:
    if rpc_url.startswith("mock://"):
        return 4_200_000, 0.0
    payload = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": "qvet-preflight",
            "method": "getSlot",
            "params": [{"commitment": "confirmed"}],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        rpc_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=4.0) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise ConnectionError(f"Solana RPC getSlot failed: {exc}") from exc
    latency_ms = (time.perf_counter() - started) * 1_000.0
    if not isinstance(body, dict) or not isinstance(body.get("result"), int):
        raise ConnectionError("Solana RPC getSlot returned an invalid response")
    return body["result"], latency_ms


async def _solana_rpc_gate(rpc_url: str) -> PreflightGate:
    try:
        slot, latency_ms = await asyncio.to_thread(_fetch_solana_slot, rpc_url)
        passed = slot > 0
        detail = "Confirmed-commitment getSlot response validated"
    except ConnectionError as exc:
        slot, latency_ms, passed, detail = 0, 0.0, False, str(exc)
    return PreflightGate(
        "solana_rpc_gateway",
        "Solana RPC Gateway Check",
        passed,
        "commissioning-loopback" if rpc_url.startswith("mock://") else "field",
        detail,
        {
            "slot": slot,
            "latencyMs": round(latency_ms, 3),
            "commitment": "confirmed",
        },
    )


def _mmu_interlock_gate() -> PreflightGate:
    backend = InMemoryCabinetBackend()
    adapter = CabinetIoAdapter(backend)
    rejected = False
    try:
        adapter.apply_phase_extension((1, 6), now_ms=0)
    except HardwareConflictError:
        rejected = True
    passed = rejected and not backend.sdlc_frames and not backend.closed_gpio_channels
    return PreflightGate(
        "mmu_conflict_interlock",
        "MMU Conflict Interlock Test",
        passed,
        "commissioning-loopback",
        "Conflicting phase pair was rejected before GPIO or SDLC transmission",
        {
            "conflictRejected": rejected,
            "gpioWritesApplied": len(backend.closed_gpio_channels),
            "sdlcFramesTransmitted": len(backend.sdlc_frames),
        },
    )


async def run_field_preflight(
    config: FieldPreflightConfiguration,
) -> FieldPreflightReport:
    gates = (
        await _sensor_link_gate(config),
        _optical_memory_gate(config),
        _cabinet_loopback_gate(),
        await _mesh_gossip_gate(),
        await _solana_rpc_gate(config.rpc_url),
        _mmu_interlock_gate(),
    )
    passed = all(gate.passed for gate in gates)
    field_evidence = {
        gate.gate_id: gate.evidence_mode
        for gate in gates
        if gate.gate_id
        in {"sensor_link", "optical_volatile_memory", "solana_rpc_gateway"}
    }
    field_ready = passed and all(mode == "field" for mode in field_evidence.values())
    generated_at_us = time.time_ns() // 1_000
    keypair = Keypair.from_seed(config.signing_seed)
    signer_role = "hardware" if field_ready else "commissioning-bench"
    unsigned: Artifact = {
        "schema": "qvet.field-preflight.v1",
        "generatedAtUs": generated_at_us,
        "passed": passed,
        "fieldReady": field_ready,
        "gates": [gate.artifact() for gate in gates],
        "signerPublicKey": str(keypair.pubkey()),
        "signerRole": signer_role,
    }
    import hashlib

    report_id = hashlib.sha256(canonical_json(unsigned).encode("utf-8")).hexdigest()[
        :24
    ]
    unsigned["reportId"] = report_id
    signature = str(keypair.sign_message(canonical_json(unsigned).encode("utf-8")))
    report = FieldPreflightReport(
        report_id,
        generated_at_us,
        gates,
        passed,
        field_ready,
        str(keypair.pubkey()),
        signer_role,
        signature,
    )
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    config.output_path.write_text(
        json.dumps(report.artifact(), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return report


def verify_preflight_report(artifact: Mapping[str, JsonValue]) -> bool:
    signature = artifact.get("signature")
    public_key = artifact.get("signerPublicKey")
    if not isinstance(signature, str) or not isinstance(public_key, str):
        return False
    unsigned: Artifact = {
        key: value for key, value in artifact.items() if key != "signature"
    }
    try:
        return Signature.from_string(signature).verify(
            Pubkey.from_string(public_key),
            canonical_json(unsigned).encode("utf-8"),
        )
    except ValueError:
        return False
