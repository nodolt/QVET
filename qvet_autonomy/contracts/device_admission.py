"""Canonical off-chain intent committed by device-required settlement."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from qvet_autonomy.contracts._base import canonical_json, serialize_value

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Identifier = Annotated[str, Field(min_length=1, max_length=128)]
PublicKey = Annotated[str, Field(pattern=r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")]


class DeviceAdmission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    version: Literal["qvet.device_admission/1"] = "qvet.device_admission/1"
    genesis: PublicKey
    registry_program: PublicKey
    marketplace_program: PublicKey
    campaign: PublicKey
    campaign_id: Identifier
    claim: PublicKey
    mission_id: Identifier
    quote_id: Identifier
    recipient: PublicKey
    mint: PublicKey
    amount_atomic: Annotated[int, Field(gt=0, le=2**53 - 1)]
    expires_at_unix: Annotated[int, Field(gt=0, lt=2**63)]
    tenant: Identifier
    manifest_sha256: Digest
    dataset_sha256: Digest
    device: PublicKey
    device_key: PublicKey
    configuration: Digest
    epoch: Annotated[int, Field(gt=0, le=2**32 - 1)]
    observed_slot: Annotated[int, Field(ge=0, lt=2**63)]

    def canonical(self) -> str:
        return canonical_json(serialize_value(self.model_dump()))

    def digest(self) -> bytes:
        return hashlib.sha256(
            b"qvet.device_admission/1\x00" + self.canonical().encode()
        ).digest()
