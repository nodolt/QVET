import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from solders.keypair import Keypair

from qvet_autonomy.collection import signed_update as update


class SignedUpdateTests(unittest.TestCase):
    def test_rejects_wrong_authority_artifact_profile_and_rollback(self) -> None:
        key = Keypair()
        raw = b"artifact"
        manifest = update.UpdateManifest(
            schema="qvet.edge_update/1",
            key_id="release-01",
            profile="radar",
            kind="model",
            release=2,
            artifact_bytes=len(raw),
            artifact_sha256=hashlib.sha256(raw).hexdigest(),
        )
        signed = update.SignedUpdate(
            manifest=manifest, signature=str(key.sign_message(manifest.signing_bytes()))
        )
        with tempfile.TemporaryDirectory() as tmp:
            store = update.UpdateStore(Path(tmp) / "state.sqlite3", "radar")
            trusted = {"release-01": str(key.pubkey())}
            with self.assertRaises(PermissionError):
                store.activate(signed, raw, {})
            with self.assertRaises(PermissionError):
                store.activate(signed, raw, {"release-01": str(Keypair().pubkey())})
            with self.assertRaises(ValueError):
                store.activate(signed, b"changed!", trusted)
            self.assertEqual(store.activate(signed, raw, trusted), 2)
            with self.assertRaises(ValueError):
                store.activate(signed, raw, trusted)
            with self.assertRaises(PermissionError):
                update.UpdateStore(Path(tmp) / "other.sqlite3", "radar_lidar").activate(
                    signed, raw, trusted
                )
            self.assertEqual(store.load("model", trusted), (signed, raw))
            with self.assertRaises(PermissionError):
                store.load("model", {})
            other = manifest.model_copy(update={"release": 3})
            newer = update.SignedUpdate(
                manifest=other, signature=str(key.sign_message(other.signing_bytes()))
            )
            with closing(sqlite3.connect(Path(tmp) / "state.sqlite3")) as db, db:
                db.execute("""CREATE TRIGGER simulated_write_failure BEFORE UPDATE ON releases
                              BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                store.activate(newer, raw, trusted)
            self.assertEqual(store.load("model", trusted), (signed, raw))
