"""Read-only Solana device registry decoding and opt-in capture verification."""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

from solders.pubkey import Pubkey

from qvet_autonomy.api.device_proof import SignedCapture

PROGRAM_ID = Pubkey.from_string("Feiwg3cZwtX7kWznaonNdSwqYokuze3cnN6ZotEb957N")
DEVICE_DISCRIMINATOR = hashlib.sha256(b"account:RegistryDevice").digest()[:8]
_DEVICE = struct.Struct("<8s32s32s32sIQBB")


def device_pda(device_id: bytes) -> tuple[Pubkey, int]:
    if len(device_id) != 32 or not any(device_id):
        raise ValueError("opaque device identifier must be 32 bytes and not all zero")
    return Pubkey.find_program_address([b"device", device_id], PROGRAM_ID)


@dataclass(frozen=True, slots=True)
class RegistryDevice:
    address: Pubkey
    device_id: bytes
    key: Pubkey
    configuration: bytes
    key_epoch: int
    lifecycle_slot: int
    finalized_slot: int
    revoked: bool

    def require_active(
        self, device_id: bytes, key: Pubkey, epoch: int, configuration: bytes
    ) -> None:
        if (
            self.revoked
            or self.device_id != device_id
            or self.key != key
            or self.key_epoch != epoch
            or self.configuration != configuration
        ):
            raise PermissionError(
                "device is not authorized for this capture and key epoch"
            )

    def verify_capture(self, capture: SignedCapture, tenant_id: str) -> str:
        manifest = capture.manifest
        if (
            manifest.tenant_id != tenant_id
            or manifest.device_id != f"sr-{self.device_id.hex()}"
            or manifest.sensor_config_hash != f"sha256:{self.configuration.hex()}"
        ):
            raise PermissionError(
                "capture does not match the registered tenant/device binding"
            )
        self.require_active(
            self.device_id, self.key, manifest.key_epoch, self.configuration
        )
        capture.verify(str(self.key))
        return capture.sha256


def read_device(
    address: Pubkey, owner: Pubkey, data: bytes, *, finalized_slot: int
) -> RegistryDevice:
    if owner != PROGRAM_ID or len(data) != _DEVICE.size:
        raise PermissionError("device account has the wrong owner or size")
    discriminator, device_id, key, configuration, epoch, slot, revoked, bump = (
        _DEVICE.unpack(data)
    )
    if (
        discriminator != DEVICE_DISCRIMINATOR
        or not any(device_id)
        or not any(key)
        or not any(configuration)
        or epoch < 1
        or revoked not in (0, 1)
        or type(finalized_slot) is not int
        or finalized_slot < slot
    ):
        raise PermissionError("invalid finalized device state")
    if device_pda(device_id) != (address, bump):
        raise PermissionError("device account does not match its canonical PDA")
    return RegistryDevice(
        address,
        device_id,
        Pubkey.from_bytes(key),
        configuration,
        epoch,
        slot,
        finalized_slot,
        bool(revoked),
    )
