"""Versioned Ed25519 capture and enrollment messages."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from solders.pubkey import Pubkey
from solders.signature import Signature

from qvet_autonomy.contracts._base import canonical_json, serialize_value
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1

_DECIMAL_FIELDS = (
    "sequence_start",
    "sequence_end",
    "capture_start_ns",
    "capture_end_ns",
)
_INT64_MAX = (1 << 63) - 1
MAX_SIGNED_CHUNKS = 256
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Decimal = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,18})$")]
Epoch = Annotated[int, Field(ge=1, le=4_294_967_295)]


class ChunkCommitment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    chunk_id: Identifier
    sha256: Digest


class CaptureManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    schema_id: Literal["qvet.capture_manifest/1"] = Field(alias="schema")
    tenant_id: Identifier
    device_id: Identifier
    session_id: Identifier
    key_epoch: Epoch
    boot_id: Identifier
    sensor_config_hash: Identifier
    firmware_version: Annotated[
        str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
    ]
    calibration_sha256: Digest
    sequence_start: Decimal
    sequence_end: Decimal
    observation_from_ns: Decimal
    observation_to_ns: Decimal
    clock_uncertainty_ns: Decimal
    chunks: list[ChunkCommitment] = Field(min_length=1, max_length=MAX_SIGNED_CHUNKS)

    @model_validator(mode="after")
    def check_bounds(self) -> CaptureManifest:
        if not 0 <= int(self.sequence_start) <= int(self.sequence_end) <= _INT64_MAX:
            raise ValueError("invalid signed sequence range")
        if (
            not 0
            <= int(self.observation_from_ns)
            <= int(self.observation_to_ns)
            <= _INT64_MAX
        ):
            raise ValueError("invalid signed observation time range")
        if int(self.clock_uncertainty_ns) > 2_000_000_000:
            raise ValueError("signed clock uncertainty exceeds the admission limit")
        if len({item.chunk_id for item in self.chunks}) != len(self.chunks):
            raise ValueError("duplicate signed chunk identifier")
        return self

    def signing_bytes(self) -> bytes:
        return b"qvet.capture_manifest/1\x00" + canonical_json(
            serialize_value(self.model_dump(by_alias=True))
        ).encode("utf-8")


class SignedCapture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    manifest: CaptureManifest
    signature: Annotated[str, Field(min_length=64, max_length=88)]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.manifest.signing_bytes()).hexdigest()

    def verify(self, public_key: str) -> None:
        verify_signature(public_key, self.signature, self.manifest.signing_bytes())


def enrollment_message(tenant: str, device: str, epoch: int, public_key: str) -> bytes:
    return b"qvet.device_enrollment/1\x00" + canonical_json(
        {
            "tenant_id": tenant,
            "device_id": device,
            "key_epoch": epoch,
            "public_key": public_key,
        }
    ).encode("utf-8")


def verify_signature(public_key: str, proof: str, message: bytes) -> None:
    try:
        key, signature = Pubkey.from_string(public_key), Signature.from_string(proof)
    except ValueError as error:
        raise PermissionError("invalid device signature encoding") from error
    if key == Pubkey.default() or not signature.verify(key, message):
        raise PermissionError("device signature verification failed")


def chunk_commitment(chunk: ObservationChunkV1) -> str:
    payload = chunk.to_dict()
    for field in _DECIMAL_FIELDS:
        payload[field] = str(payload[field])
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
