"""Independent custody of acknowledged, signed sessions."""

from __future__ import annotations

import sqlite3
import time
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qvet_autonomy.api.device_proof import CaptureManifest
from qvet_autonomy.api.protection import Custody, Reader, RecoverySet
from qvet_autonomy.api.recovery import settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.field_capture import queue_capture
from qvet_autonomy.collection.spool import CaptureSpool
from qvet_autonomy.world.landmark_revision import NS
from scripts.pilot_recovery import api, enroll, stage, upload
from scripts.protected_capture import generation, provision
from scripts.worldgraph_capture import OWNER
from scripts.worldgraph_scene import PINS, START


class ProtectionTests(unittest.TestCase):
    def test_completion_has_durable_handoff_before_device_loss(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            live = settings_at(root / "live")
            device = enroll(live, "rig0")
            path = stage(
                root, device, "aftercut", int(time.time()) - START // NS - 90, PINS
            )
            with api(live) as client:
                upload(str(client.base_url), device, path)
            with api(live) as restarted:
                base = "/api/autonomy/v1/captures/sessions/aftercut"
                headers = {"Authorization": "Bearer " + device.token}
                current = restarted.get(base, headers=headers).raise_for_status().json()
                self.assertEqual(current["status"], "READY")
                self.assertEqual(current.get("protection"), "pending")
                self.assertEqual(restarted.get(base).status_code, 401)

    def test_backpressure_migration_and_interrupted_cleanup(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            live = settings_at(root / "live")
            device = enroll(live, "rig0")
            archive = provision(root)
            second = int(time.time()) - START // NS - 150
            path = stage(root, device, "first", second, PINS)
            new = stage(root, device, "second", second + 25, PINS)
            with api(live) as client:
                upload(str(client.base_url), device, path)
            with closing(sqlite3.connect(path)) as legacy, legacy:
                legacy.execute("DROP TABLE custody")
            with (
                CaptureSpool(path, byte_limit=2**24) as original,
                CaptureSpool(new, byte_limit=2**24) as staged,
            ):
                self.assertEqual(original.protection("first"), "unknown")
                used = original.stats().retained_bytes
                limit = max(used, staged.stats().queued_bytes)
            package = root / "second"
            m = CaptureManifest.model_validate_json(
                (package / "manifest.json").read_bytes()
            )
            args = (
                str(device.key.pubkey()),
                str(device.key.sign_message(m.signing_bytes())),
            )
            generation(live, archive)
            verifier = Custody(live.enterprise_database_path, archive)
            with CaptureSpool(path, byte_limit=limit) as spool:
                self.assertFalse(queue_capture(package, spool, *args))
                with (
                    patch("os.link", side_effect=OSError(28, "no space")),
                    self.assertRaises(OSError),
                ):
                    spool.protect("first", verifier, reclaim=True)
                self.assertEqual(spool.stats().retained_bytes, used)
                self.assertEqual(archive.coverage()["unresolved"], 1)
            with (
                patch.object(
                    Reader, "read", side_effect=OSError("connection lost after write")
                ),
                self.assertRaises(OSError),
            ):
                verifier.drain(live.capture_root)
            self.assertEqual(verifier.drain(live.capture_root), 0)
            with patch("time.time_ns", return_value=time.time_ns() + 4 * NS):
                resumed = Custody(live.enterprise_database_path, archive)
                self.assertEqual(resumed.drain(live.capture_root), 1)
            self.assertEqual(verifier.drain(live.capture_root), 0)
            with CaptureSpool(path, byte_limit=limit) as spool:
                spool.protect("first", verifier)
                self.assertEqual(spool.protection_metrics()["reclaimable_bytes"], used)
                self.assertFalse(queue_capture(package, spool, *args))
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("""CREATE TRIGGER interrupt BEFORE DELETE ON upload_requests
                    BEGIN SELECT RAISE(ABORT,'power cut'); END""")
            with (
                CaptureSpool(path, byte_limit=limit) as spool,
                self.assertRaises(sqlite3.IntegrityError),
            ):
                spool.protect("first", verifier, reclaim=True)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("DROP TRIGGER interrupt")
            with CaptureSpool(path, byte_limit=limit) as spool:
                self.assertEqual(spool.stats().retained_bytes, used)
                self.assertEqual(spool.protection_metrics()["blocked"], 1)
                self.assertEqual(spool.protect("first", verifier, reclaim=True), used)
            with CaptureSpool(path, byte_limit=limit) as spool:
                self.assertEqual(spool.protect("first", verifier, reclaim=True), 0)
                self.assertEqual(spool.stats().retained_bytes, 0)
                self.assertTrue(queue_capture(package, spool, *args))
                self.assertEqual(spool.stats().queued_captures, 1)

    def test_gaps_and_rollback_never_grant_permission(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            live = settings_at(root / "live")
            device = enroll(live, "rig0")
            archive = provision(root)
            second = int(time.time()) - START // NS - 150
            with api(live):
                pass
            g = generation(live, archive)
            verifier = Custody(live.enterprise_database_path, archive)
            with api(live) as client:
                for j in range(3):
                    path = stage(root, device, f"sample{j}", second + 20 * j, PINS)
                    upload(str(client.base_url), device, path)
            verifier.recover_pending(live.capture_root, "sample0")
            with (
                patch("os.link", side_effect=OSError("offline")),
                self.assertRaises(OSError),
            ):
                verifier.recover_pending(live.capture_root, "sample1")
            verifier.recover_pending(live.capture_root, "sample2")
            self.assertEqual(
                archive.pending(),
                {"sample0": "verified", "sample1": "pending", "sample2": "verified"},
            )
            with self.assertRaisesRegex(ValueError, "unresolved"):
                archive.restore_to(root / "target")
            self.assertFalse((root / "target").exists())
            proof = verifier.recover_pending(live.capture_root, "sample1")
            _, requests = archive.read_capture("sample1")
            for invalid in (
                replace(proof, tenant="outside"),
                replace(proof, epoch=2),
                replace(proof, generation="0" * 64),
            ):
                with self.assertRaises(ValueError):
                    verifier.permit(invalid, requests)
            with (
                patch("time.time_ns", return_value=g.valid_until_ns),
                self.assertRaisesRegex(ValueError, "expired"),
            ):
                archive.restore_to(root / "target")
            short = g.model_copy(update={"minimum_remaining_ns": 86400 * NS})
            with (
                patch.object(RecoverySet, "grant", return_value=short),
                self.assertRaisesRegex(ValueError, "permission"),
            ):
                verifier.permit(proof, requests)
            key = archive.reader.key_file
            key.rename(root / "missing")
            with self.assertRaises(ValueError):
                archive.restore_to(root / "target")
            (root / "missing").rename(key)
            obj = archive.reader.objects / proof.digest
            data = obj.read_bytes()
            for bad in (data[:19], data[:-1] + bytes([data[-1] ^ 1])):
                obj.write_bytes(bad)
                with self.assertRaises(ValueError):
                    archive.restore_to(root / "target")
                self.assertFalse((root / "target").exists())
            obj.write_bytes(data)
            with (
                patch("os.link", side_effect=OSError("failed rotation")),
                self.assertRaises(OSError),
            ):
                generation(live, archive)
            self.assertEqual(g, archive.grant())
            with (
                patch.object(
                    Path, "rename", side_effect=OSError("interrupted promotion")
                ),
                self.assertRaises(OSError),
            ):
                archive.restore_to(root / "target")
            self.assertFalse((root / "target").exists())
            archive.restore_to(root / "target")
            generation(live, archive)
            with self.assertRaises(ValueError):
                verifier.permit(proof, requests)
            archive.hold(deleted=frozenset({"sample1"}))
            with EnterpriseStore(
                live.enterprise_database_path, live.capture_root
            ) as db:
                db.revoke_device_key(OWNER, device.name, 1)
            with api(live) as client:
                method, route, body = requests[0]
                response = client.request(
                    method,
                    route,
                    content=body,
                    headers={
                        "Authorization": "Bearer " + device.token,
                        "Content-Type": "application/json",
                    },
                )
                self.assertEqual(response.status_code, 401)
            with self.assertRaisesRegex(ValueError, "review"):
                archive.restore_to(root / "withdrawn")
            with self.assertRaisesRegex(ValueError, "deletion rollback"):
                generation(live, archive)
