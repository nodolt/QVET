"""A committed completion survives a service restart before publication."""

import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from qvet_autonomy.api.capture_worker import CaptureWorker
from qvet_autonomy.api.recovery import settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.spool import CaptureSpool
from qvet_autonomy.world.landmark_revision import NS
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_recovery import api, enroll, stage, upload
from scripts.worldgraph_capture import OWNER, profile
from scripts.worldgraph_scene import PINS, START


class RestartTests(unittest.TestCase):
    def test_repeated_signed_completion(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            live = settings_at(root / "live")
            rig = enroll(live, "rig0")
            spool = stage(
                root, rig, "repeat", int(time.time()) - START // NS - 120, PINS
            )
            with api(live) as client:
                upload(str(client.base_url), rig, spool)
            with CaptureSpool(spool, byte_limit=32 * 1024**2) as queue:
                method, path, body = queue.retained("repeat")[-1]
            self.assertTrue(path.endswith("/complete"))
            with api(live) as second:
                reply = second.request(
                    method,
                    path,
                    content=body,
                    headers={
                        "Authorization": "Bearer " + rig.token,
                        "Content-Type": "application/json",
                    },
                )
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.json()["status"], "READY")
            with (
                EnterpriseStore(live.enterprise_database_path, live.capture_root) as db,
                WorldGraphStore(live.worldgraph_database_path) as world,
            ):
                s = db.capture_session(OWNER, "repeat")
                worker = CaptureWorker(
                    db,
                    world,
                    calibrations={
                        (OWNER, rig.name, s.sensor_config_hash): profile(rig.name)
                    },
                )
                self.assertEqual(worker.run_once(), "PUBLISHED")
                self.assertIsNone(worker.run_once())
                self.assertEqual(
                    db.capture_session(OWNER, "repeat").published_tile_version, 1
                )
            with closing(sqlite3.connect(live.worldgraph_database_path)) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM world_tile_versions").fetchone(),
                    (1,),
                )
