import json
import struct
import unittest
from pathlib import Path

from solders.pubkey import Pubkey

from qvet_autonomy.api import device_registry as registry


class DeviceRegistryTests(unittest.TestCase):
    def test_generated_interface_matches_capture_verifier(self) -> None:
        idl_path = (
            Path(__file__).resolve().parents[2] / "solana/idl/qvet_device_registry.json"
        )
        idl = json.loads(idl_path.read_bytes())
        self.assertEqual(idl["address"], str(registry.PROGRAM_ID))
        device = next(
            item for item in idl["accounts"] if item["name"] == "RegistryDevice"
        )
        self.assertEqual(bytes(device["discriminator"]), registry.DEVICE_DISCRIMINATOR)
        registration = next(
            ix for ix in idl["instructions"] if ix["name"] == "register_device"
        )
        required_signers = {
            item["name"] for item in registration["accounts"] if item.get("signer")
        }
        self.assertEqual(required_signers, {"issuer", "device_key", "payer"})
        rotation = next(
            ix for ix in idl["instructions"] if ix["name"] == "rotate_device"
        )
        self.assertEqual(rotation["args"][0], {"name": "expected_epoch", "type": "u32"})

    def test_rejects_substituted_account_owners_seeds_and_revoked_state(self) -> None:
        device_id = bytes(range(1, 33))
        address, bump = registry.device_pda(device_id)
        key = Pubkey.new_unique()
        data = struct.pack(
            "<8s32s32s32sIQBB",
            registry.DEVICE_DISCRIMINATOR,
            device_id,
            bytes(key),
            b"c" * 32,
            4,
            42,
            1,
            bump,
        )
        with self.assertRaises(PermissionError):
            registry.read_device(address, Pubkey.new_unique(), data, finalized_slot=45)
        with self.assertRaises(PermissionError):
            registry.read_device(address, registry.PROGRAM_ID, data, finalized_slot=40)
        with self.assertRaises(PermissionError):
            registry.read_device(
                Pubkey.new_unique(), registry.PROGRAM_ID, data, finalized_slot=45
            )
        record = registry.read_device(
            address, registry.PROGRAM_ID, data, finalized_slot=45
        )
        self.assertEqual(record.key_epoch, 4)
        self.assertTrue(record.revoked)
        with self.assertRaises(PermissionError):
            record.require_active(device_id, key, 4, b"c" * 32)
