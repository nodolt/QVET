"""Replay, independent pins, and operator control regressions."""

import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from qvet_autonomy.api.corridors import CorridorStore
from qvet_autonomy.api.export_policy import ExportPolicy, check_properties
from qvet_autonomy.api.recovery import authority, restore, settings_at, snapshot, verify
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.spool import CaptureSpool
from qvet_autonomy.world.landmark_revision import NS
from scripts.pilot_backup import command
from scripts.pilot_monitor import observe, render
from scripts.pilot_recovery import api, enroll, stage, upload
from scripts.pilot_repair import loopback, replay
from scripts.worldgraph_capture import OWNER
from scripts.worldgraph_scene import PINS, START


class RetainedTests(unittest.TestCase):
    def test_aftercut_survives_acknowledgement(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            live = settings_at(root / "live")
            device = enroll(live, "rig0")
            epoch = int(time.time()) - START // NS - 90
            spool = stage(root, device, "aftercut", epoch, PINS)
            with closing(sqlite3.connect(spool)) as connection:
                expected = connection.execute(
                    "SELECT method,path,payload FROM upload_requests ORDER BY step"
                ).fetchall()
            with api(live) as client:
                upload(str(client.base_url), device, spool)
            with closing(sqlite3.connect(spool)) as connection:
                self.assertEqual(
                    len(expected),
                    connection.execute(
                        "SELECT COUNT(*) FROM upload_requests"
                    ).fetchone()[0],
                )
            with CaptureSpool(spool, byte_limit=1) as saved:
                self.assertGreater(saved.stats().retained_bytes, 0)
                self.assertIsNone(saved.upload_one(lambda *_: "wrong"))
                seen: list[tuple[str, str, bytes]] = []

                def record(method: str, path: str, payload: bytes) -> str:
                    seen.append((method, path, payload))
                    return "aftercut"

                saved.replay("aftercut", record)
                self.assertEqual(expected, seen)

    def test_busy_stale_deleted_and_revoked_fail_closed(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            service = root / "live"
            live = settings_at(service)
            device = enroll(live, "rig0")
            path = stage(
                root, device, "probe", int(time.time()) - START // NS - 90, PINS
            )
            with api(live) as client:
                upload(str(client.base_url), device, path)
                self.assertEqual(
                    replay(
                        str(client.base_url),
                        device.token,
                        path,
                        "probe",
                        deleted=frozenset({"probe"}),
                    ),
                    "quarantined",
                )
            with CorridorStore(live.enterprise_database_path):
                pass
            target = root / "backup"
            with closing(sqlite3.connect(live.workflow_database_path)) as writer:
                writer.execute("BEGIN IMMEDIATE")
                with self.assertRaises(sqlite3.OperationalError):
                    snapshot(live, target)
                self.assertFalse(target.exists())
            saved = snapshot(live, target)
            trusted = authority(live.enterprise_database_path)
            with self.assertRaisesRegex(ValueError, "stale buyer checkpoint"):
                restore(
                    target,
                    root / "new",
                    saved.sha256,
                    current_authority=trusted,
                    checkpoint=("future", 2, "0" * 64),
                )
            with self.assertRaisesRegex(ValueError, "deletion"):
                restore(
                    target,
                    root / "new",
                    saved.sha256,
                    current_authority=trusted,
                    deleted_sessions=frozenset({"probe"}),
                )
            with self.assertRaisesRegex(ValueError, "authority"):
                restore(target, root / "new", saved.sha256)
            with EnterpriseStore(
                live.enterprise_database_path, live.capture_root
            ) as db:
                db.revoke_device_key(OWNER, device.name, 1)
            with self.assertRaisesRegex(ValueError, "authority"):
                restore(
                    target,
                    root / "new",
                    saved.sha256,
                    current_authority=authority(live.enterprise_database_path),
                )
            self.assertFalse((root / "new").exists())
            (target / "workflow.sqlite3").unlink()
            with self.assertRaisesRegex(ValueError, "component"):
                verify(target, saved.sha256)

    def test_local_redacted_receiver_persists_transitions(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            service = root / "live"
            live = settings_at(service)
            with self.assertRaisesRegex(ValueError, "incomplete service"):
                command("dry-run", service, root / "sink", root / "trust")
            device = enroll(live, "rig0")
            sentinel = "SENTINEL123"
            with EnterpriseStore(
                live.enterprise_database_path, live.capture_root
            ) as db:
                db.create_tenant(sentinel, sentinel)
            trust = root / "trust"
            trust.mkdir()
            receiver = root / "events.db"
            with api(live):
                (service / "running").touch()
                with self.assertRaisesRegex(RuntimeError, "drain"):
                    command("backup", service, root / "sink", trust)
                (service / "running").unlink()
            (trust / "backup.lock").touch()
            with self.assertRaises(FileExistsError):
                command("backup", service, root / "sink", trust)
            (trust / "backup.lock").unlink()
            for n in (1, 1, 0, 0):
                (trust / "unresolved").write_text(str(n))
                body = render(
                    observe(service, root / "sink", trust, receiver, backup_limit=10)
                )
                self.assertIn("qvet_ready 0", body)
                self.assertNotIn(sentinel, body)
            with closing(sqlite3.connect(receiver)) as log:
                rows = log.execute(
                    "SELECT status,reference FROM events WHERE category='acknowledgements' ORDER BY rowid"
                ).fetchall()
                self.assertEqual([a for a, b in rows], ["firing", "resolved"])
                self.assertEqual(rows[0][1], rows[1][1])
            for value in (device.token, sentinel, "PAYMENT-SIGNATURE", "Bearer "):
                self.assertNotIn(value.encode(), receiver.read_bytes())
            for origin in (
                "https://example.org",
                "http://127.0.0.1:80@other",
                "http://0.0.0.0:1000",
            ):
                with self.assertRaises(ValueError):
                    loopback(origin)

    def test_release_config_rejects_expiry_and_identifiers(self) -> None:
        approval = ExportPolicy(
            version="qvet.export/1",
            source="owned",
            purpose="landmark_discovery",
            fields="static_radar_landmarks/1",
            destination="entitled_corridor_buyer",
            rights_reference="fixture",
            expires_ns=100,
            retain_until_ns=101,
        )
        approval.validate_use("fixture", 99)
        with self.assertRaises(ValueError):
            approval.validate_use("fixture", 100)
        with self.assertRaises(ValueError):
            ExportPolicy.model_validate(
                {**approval.model_dump(), "destination": "public"}
            )
        with self.assertRaises(ValueError):
            check_properties({"driver": "SENTINEL123"})
