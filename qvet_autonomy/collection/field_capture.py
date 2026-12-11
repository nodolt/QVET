"""Prepare validated MCAP for external signing and the durable capture spool."""

from __future__ import annotations

import argparse
from itertools import islice, pairwise
from pathlib import Path

from qvet_autonomy.api.device_proof import (
    CaptureManifest,
    ChunkCommitment,
    SignedCapture,
    chunk_commitment,
)
from qvet_autonomy.collection.spool import CaptureSpool, _read
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.ingest.capture_geometry import validate_capture_geometry
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.records import DeviceConfigV1
from qvet_autonomy.replay.session_reader import SessionReader

_MAX_EVENTS = 8192
_MAX_BYTES = 32 * 1024**2
_MAX_CHUNK_BYTES = 8 * 1024**2


def prepare_capture(
    mcap: Path,
    output: Path,
    *,
    tenant: str,
    device: str,
    epoch: int,
    boot: str,
    calibration_sha256: str,
    clock_uncertainty_ns: int,
) -> CaptureManifest:
    if not 0 < mcap.stat().st_size <= _MAX_BYTES:
        raise ValueError("capture file exceeds the host limit")
    events = tuple(islice(SessionReader(mcap).iter_events(), _MAX_EVENTS + 1))
    if (
        not 3 <= len(events) <= _MAX_EVENTS
        or sum(len(event.encoded_data) for event in events) > _MAX_BYTES
        or events[0].topic != "/qvet/device_config"
        or sum(event.topic == "/qvet/device_config" for event in events) != 1
        or not {"/qvet/radar", "/qvet/gnss"}.issubset(event.topic for event in events)
        or any(b.sequence != a.sequence + 1 for a, b in pairwise(events))
    ):
        raise ValueError(
            "capture requires one configuration and bounded contiguous radar and pose records"
        )
    config = DeviceConfigV1.from_dict(events[0].payload)
    validate_capture_geometry(events)
    chunks = events_to_observation_chunks(
        events,
        session_id=config.session_id,
        sensor_config_hash=config.sensor_config_hash,
        firmware_version=config.firmware_version,
        max_events_per_chunk=32,
    )
    if sum(chunk.uncompressed_size_bytes for chunk in chunks) > _MAX_BYTES:
        raise ValueError("canonical capture payload exceeds the processing limit")
    manifest = CaptureManifest(
        schema="qvet.capture_manifest/1",
        tenant_id=tenant,
        device_id=device,
        session_id=config.session_id,
        key_epoch=epoch,
        boot_id=boot,
        sensor_config_hash=config.sensor_config_hash,
        firmware_version=config.firmware_version,
        calibration_sha256=calibration_sha256,
        sequence_start=str(events[0].sequence),
        sequence_end=str(events[-1].sequence),
        observation_from_ns=str(events[0].log_time_ns),
        observation_to_ns=str(events[-1].log_time_ns),
        clock_uncertainty_ns=str(clock_uncertainty_ns),
        chunks=[
            ChunkCommitment(chunk_id=chunk.chunk_id, sha256=chunk_commitment(chunk))
            for chunk in chunks
        ],
    )
    encoded = [chunk.to_json().encode() for chunk in chunks]
    if any(len(chunk) > _MAX_CHUNK_BYTES for chunk in encoded):
        raise ValueError("a capture chunk exceeds the upload request limit")
    output.mkdir()
    for index, chunk in enumerate(encoded):
        with (output / f"chunk-{index:06d}.json").open("xb") as stream:
            stream.write(chunk)
    with (output / "manifest.json").open("xb") as stream:
        stream.write(manifest.model_dump_json(by_alias=True).encode())
    with (output / "signing-message.bin").open("xb") as stream:
        stream.write(manifest.signing_bytes())
    return manifest


def queue_capture(
    directory: Path,
    spool: CaptureSpool,
    public_key: str,
    signature: str,
) -> bool:
    manifest = CaptureManifest.model_validate_json(
        _read(directory / "manifest.json", 256 * 1024)
    )
    signed = SignedCapture(manifest=manifest, signature=signature)
    signed.verify(public_key)
    remaining = 2 * _MAX_BYTES
    chunks: list[ObservationChunkV1] = []
    for index in range(len(manifest.chunks)):
        raw = _read(
            directory / f"chunk-{index:06d}.json", min(remaining, _MAX_CHUNK_BYTES)
        )
        remaining -= len(raw)
        chunks.append(ObservationChunkV1.from_json(raw.decode()))
    return spool.enqueue(signed, tuple(chunks), public_key=public_key)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("mcap", type=Path)
    prepare.add_argument("package", type=Path)
    for flag in ("tenant", "device", "boot", "calibration-sha256"):
        prepare.add_argument(f"--{flag}", required=True)
    prepare.add_argument("--epoch", type=int, required=True)
    prepare.add_argument("--clock-uncertainty-ns", type=int, required=True)
    queue = commands.add_parser("enqueue")
    queue.add_argument("package", type=Path)
    queue.add_argument("--public-key", required=True)
    queue.add_argument("--signature", required=True)
    queue.add_argument("--db", type=Path, required=True)
    queue.add_argument("--limit-bytes", type=int, required=True)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            manifest = prepare_capture(
                args.mcap,
                args.package,
                tenant=args.tenant,
                device=args.device,
                epoch=args.epoch,
                boot=args.boot,
                calibration_sha256=args.calibration_sha256,
                clock_uncertainty_ns=args.clock_uncertainty_ns,
            )
            print(
                f"{manifest.session_id}: {len(manifest.chunks)} chunks ready for signing"
            )
        else:
            with CaptureSpool(args.db, byte_limit=args.limit_bytes) as spool:
                if not queue_capture(
                    args.package, spool, args.public_key, args.signature
                ):
                    parser.exit(1, "Spool full; capture was not queued.\n")
    except (OSError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
