"""Signed fixtures for recovery scheduling and authority expiry."""

from __future__ import annotations

import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qvet_autonomy.api.protection import Custody, Renewal
from qvet_autonomy.api.protection_queue import claim, require_hold
from qvet_autonomy.api.recovery import settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.spool import CaptureSpool, http_transport
from qvet_autonomy.world.landmark_revision import NS
from scripts.pilot_recovery import api, enroll, stage, upload
from scripts.protected_capture import generation, provision
from scripts.protection_worker import health
from scripts.worldgraph_capture import OWNER
from scripts.worldgraph_scene import PINS, START


class Lifecycle(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.live = settings_at(self.root / "live")
        self.a = provision(self.root)
        self.c = Custody(self.live.enterprise_database_path, self.a)
        self.bad = enroll(self.live, "rig0")
        self.good = enroll(self.live, "rig1")
        with api(self.live):
            pass

    def test_fair(self) -> None:
        with api(self.live) as client:
            for i in range(5):
                device = self.bad if i < 4 else self.good
                path = stage(
                    self.root,
                    device,
                    f"item{i}",
                    int(time.time()) - START // NS - 300 + i * 25,
                    PINS,
                )
                upload(str(client.base_url), device, path)
        with EnterpriseStore(self.c.service, self.live.capture_root) as db:
            db.revoke_device_key(OWNER, self.bad.name, 1)
        generation(self.live, self.a)
        failures = 0
        for _ in range(3):
            try:
                self.c.drain(self.live.capture_root, limit=2)
            except ValueError:
                failures += 1
        self.assertEqual((failures, self.a.pending()), (0, {"item4": "verified"}))

    def test_expired_hold(self) -> None:
        g = generation(self.live, self.a)
        with patch("time.time_ns", return_value=g.valid_until_ns):
            with self.assertRaisesRegex(ValueError, "expired"):
                generation(self.live, self.a)
            self.a.hold(deleted=frozenset({"withdrawn"}))
            with self.assertRaisesRegex(ValueError, "expired"):
                self.a.grant()

    def test_concurrent_claims_restart_held_and_resolution(self) -> None:
        generation(self.live, self.a)
        start = int(time.time()) - START // NS - 200
        with api(self.live) as client:
            for i in range(4):
                upload(
                    str(client.base_url),
                    self.good,
                    stage(self.root, self.good, f"fresh{i}", start + i * 20, PINS),
                )
        with closing(sqlite3.connect(self.c.service)) as db:
            self.assertIsNotNone(claim(db))
        with ThreadPoolExecutor(2) as workers:
            totals = list(
                workers.map(
                    lambda _: self.c.drain(self.live.capture_root, limit=3), range(2)
                )
            )
        self.assertEqual(sum(totals), 3)
        self.assertEqual(self.c.drain(self.live.capture_root), 0)
        with patch("time.time_ns", return_value=time.time_ns() + 61 * NS):
            self.assertEqual(self.c.drain(self.live.capture_root), 1)
        self.assertEqual(self.a.coverage()["verified"], 4)
        status = health(self.c.service)
        self.assertEqual((status["attempts"], status["unique"]), (5, 4))
        with (
            closing(sqlite3.connect(self.c.service)) as connection,
            ThreadPoolExecutor(1) as pool,
        ):
            wait = pool.submit(self.interlock)
            for _ in range(40):
                if connection.execute("SELECT 1 FROM protection_barrier").fetchone():
                    break
                time.sleep(0.05)
            self.c.drain(self.live.capture_root)
            wait.result()
        with CaptureSpool(self.root / "fresh0.db", byte_limit=2**24) as spool:
            with self.assertRaises(ValueError):
                spool.protect("fresh0", self.c, reclaim=True)
            self.assertGreater(spool.stats().retained_bytes, 0)
        with self.assertRaises(ValueError):
            self.a.restore_to(self.root / "stale")
        generation(self.live, self.a)
        with CaptureSpool(self.root / "fresh0.db", byte_limit=2**24) as spool:
            self.assertGreater(spool.protect("fresh0", self.c, reclaim=True), 0)
            self.assertEqual(spool.protect("fresh0", self.c, reclaim=True), 0)

    def interlock(self) -> None:
        with closing(sqlite3.connect(self.c.service)) as db:
            require_hold(db)

    def test_spool_migration_and_fairness(self) -> None:
        generation(self.live, self.a)
        second = int(time.time()) - START // NS - 200
        path = stage(self.root, self.good, "early", second, PINS)
        other = stage(self.root, self.good, "later", second + 25, PINS)
        with CaptureSpool(path, byte_limit=2**24) as spool:
            from qvet_autonomy.api.device_proof import CaptureManifest
            from qvet_autonomy.collection.field_capture import queue_capture

            m = CaptureManifest.model_validate_json(
                (self.root / "later" / "manifest.json").read_bytes()
            )
            self.assertTrue(
                queue_capture(
                    self.root / "later",
                    spool,
                    str(self.good.key.pubkey()),
                    str(self.good.key.sign_message(m.signing_bytes())),
                )
            )
            self.assertTrue(other.exists())
        with closing(sqlite3.connect(path)) as db:
            db.execute("DROP TABLE protection_retry")

        def migrate(_: int) -> int:
            with CaptureSpool(path, byte_limit=2**24) as spool:
                return spool.stats().queued_captures

        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(list(pool.map(migrate, range(3))), [2] * 3)
        with api(self.live) as client, CaptureSpool(path, byte_limit=2**24) as spool:
            send = http_transport(str(client.base_url).rstrip("/"), self.good.token)
            self.assertEqual(spool.upload_one(send), "early")
            self.assertEqual(spool.upload_one(send), "later")
            with (
                patch.object(Custody, "protect", side_effect=ValueError("quarantine")),
                self.assertRaises(ValueError),
            ):
                spool.upload_one(send, custody=self.c)
            spool.upload_one(send, custody=self.c)
            self.assertEqual(spool.protection("early"), "blocked")
            self.assertEqual(spool.protection("later"), "reclaimable")
            self.assertTrue(spool.retained("early"))

    def test_bounded_client_retry(self) -> None:
        generation(self.live, self.a)
        start = int(time.time()) - START // NS - 200
        one = stage(self.root, self.good, "a1", start, PINS)
        two = stage(self.root, self.good, "a2", start + 25, PINS)
        with api(replace(self.live, protection_limit=1)) as client:
            headers = {"Authorization": "Bearer " + self.good.token}
            url = "/api/autonomy/v1/captures/sessions/a1"
            upload(str(client.base_url), self.good, one)
            sha = client.get(url, headers=headers).json()["capture_manifest_sha256"]

            def status(pin: str) -> str:
                return str(
                    client.get(url, headers=headers, params={"durability": pin}).json()[
                        "durability"
                    ]["state"]
                )

            self.assertEqual(status(sha), "unavailable")
            self.assertEqual(status("0" * 64), "conflict")
            self.assertEqual(
                client.get(
                    url,
                    headers={"Authorization": "Bearer " + self.bad.token},
                    params={"durability": sha},
                ).status_code,
                404,
            )
            with CaptureSpool(two, byte_limit=2**24) as spool:
                send = http_transport(str(client.base_url).rstrip("/"), self.good.token)
                with self.assertRaises(OSError):
                    spool.upload_one(send)
                self.assertEqual(spool.stats().queued_captures, 1)
                self.c.drain(self.live.capture_root)
                self.assertEqual(spool.upload_one(send), "a2")
                url = url[:-1] + "2"
                self.assertEqual(
                    status(
                        client.get(url, headers=headers).json()[
                            "capture_manifest_sha256"
                        ]
                    ),
                    "pending",
                )
            self.assertEqual(self.a.pending(), {"a1": "verified"})
            self.assertEqual(self.a.coverage()["unwitnessed"], -1)

    def test_expiry_reconciliation_and_import(self) -> None:
        g = generation(self.live, self.a)
        path = stage(
            self.root, self.good, "carry", int(time.time()) - START // NS - 90, PINS
        )
        with api(self.live) as client:
            upload(str(client.base_url), self.good, path)
        proof = self.c.recover_pending(self.live.capture_root, "carry")
        with closing(self.a.db()) as db:
            inventory = self.a._inventory(db, g)
        decision = Renewal(
            serial=1,
            generation=g.generation,
            control=sha256(g.model_dump_json().encode()).hexdigest(),
            access=g.access,
            history=(),
            deleted=frozenset(),
            checkpoint=None,
            inventory=inventory,
            issued_ns=g.valid_until_ns,
            until_ns=g.valid_until_ns + 300 * NS,
            approval="a" * 64,
        )
        with patch("time.time_ns", return_value=g.valid_until_ns - 1):
            self.assertEqual(self.a.grant(), g)
            with self.assertRaises(ValueError):
                self.a.reauthorize(decision)
        with patch("time.time_ns", return_value=g.valid_until_ns):
            with self.assertRaises(ValueError):
                self.a.replay("carry", lambda *_: "carry")
            with self.assertRaises(ValueError):
                self.a.restore_to(self.root / "expired")
            with (
                CaptureSpool(path, byte_limit=2**24) as spool,
                self.assertRaises(ValueError),
            ):
                self.c.permit(proof, spool.retained("carry"))
        with patch("time.time_ns", return_value=g.valid_until_ns + NS):
            for change in (
                {"generation": "0" * 64},
                {"access": "1" * 64},
                {"history": ("2" * 64,)},
                {"serial": 2},
                {"inventory": "3" * 64},
                {"deleted": frozenset({"carry"})},
                {"until_ns": g.retain_until_ns + 1},
            ):
                with self.assertRaises(ValueError):
                    self.a.reauthorize(decision.model_copy(update=change))
            key = self.a.reader.key_file
            key.rename(self.root / "offline")
            with self.assertRaises(ValueError):
                self.a.reauthorize(decision)
            (self.root / "offline").rename(key)
            witness = self.a.trust / "witness.db"
            witness.rename(self.root / "previous")
            with self.assertRaises(sqlite3.Error):
                self.a.reauthorize(decision)
            (self.root / "previous").rename(witness)
            (self.root / "live").rename(self.root / "gone")

            def renew(_: int) -> int:
                try:
                    self.a.reauthorize(decision)
                except ValueError:
                    return 0
                return 1

            with ThreadPoolExecutor(2) as workers:
                self.assertEqual(sum(workers.map(renew, range(2))), 1)
            self.assertEqual(self.a.grant().retain_until_ns, g.retain_until_ns)
            with self.assertRaises(ValueError):
                self.a.preflight(decision)
            renewed = self.a.grant()
            current = decision.model_copy(
                update={
                    "serial": 2,
                    "control": sha256(renewed.model_dump_json().encode()).hexdigest(),
                }
            )
            self.a.preflight(current)
            self.a.export(self.root / "sealed", current)
            fresh = self.a.restore_to(self.root / "new")
            with EnterpriseStore(
                fresh.enterprise_database_path, fresh.capture_root
            ) as restored:
                self.assertTrue(restored.serving_allowed())
                with patch("time.time_ns", return_value=current.until_ns):
                    self.assertFalse(restored.serving_allowed())
        with (
            patch("time.time_ns", return_value=g.retain_until_ns),
            self.assertRaises(ValueError),
        ):
            self.a.reauthorize(
                current.model_copy(
                    update={
                        "issued_ns": g.retain_until_ns,
                        "until_ns": g.retain_until_ns + NS,
                    }
                )
            )
