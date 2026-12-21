"""Local recovery integrity, scoped discovery and wire contract guards."""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.recovery import restore, settings_at, snapshot
from qvet_autonomy.api.store import EnterpriseStore
from scripts.pilot_contract import fingerprint


class PilotRecoveryTests(unittest.TestCase):
    def test_mixed_component_and_foreign_pin_block_restore(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            active = settings_at(root / "service")
            with TestClient(create_app(active)) as client:
                self.assertEqual(client.get("/health/ready").status_code, 200)
            backup = root / "backup"
            pin = snapshot(active, backup)
            with EnterpriseStore(
                active.enterprise_database_path, active.capture_root
            ) as db:
                db.create_tenant("later", "outside the cutoff")
            newer = root / "second"
            other = snapshot(active, newer)
            with self.assertRaisesRegex(ValueError, "pin mismatch"):
                restore(backup, root / "rejected", other.sha256)
            (backup / "enterprise.sqlite3").write_bytes(
                (newer / "enterprise.sqlite3").read_bytes()
            )
            with self.assertRaisesRegex(ValueError, "component mismatch"):
                restore(backup, root / "rejected", pin.sha256)
            self.assertFalse((root / "rejected").exists())
            with self.assertRaises(FileExistsError):
                restore(newer, root / "service", other.sha256)
            # Round-trip a locally generated snapshot through a portable archive.
            archive = shutil.make_archive(str(root / "export"), "zip", newer)
            shutil.unpack_archive(archive, root / "import")
            recovered = restore(root / "import", root / "fresh", other.sha256)
            with TestClient(create_app(recovered)) as client:
                self.assertEqual(client.get("/health/ready").status_code, 200)

    def test_wire_contract_describes_actual_auth_and_checkout(self) -> None:
        with (
            TemporaryDirectory() as tmp,
            TestClient(create_app(settings_at(Path(tmp)))) as client,
        ):
            contract = client.get("/openapi.json").json()
            self.assertEqual(
                contract["components"]["securitySchemes"]["EnterpriseBearer"]["scheme"],
                "bearer",
            )
            self.assertEqual(
                fingerprint(contract),
                "c5b87035d3222903171385e1991b19673138e300dbaeb5d817f47452ca95413c",
            )
            paths = contract["paths"]
            for path, methods in paths.items():
                for op in methods.values():
                    if path.startswith("/health/"):
                        self.assertNotIn("security", op)
                    else:
                        self.assertEqual(op["security"], [{"EnterpriseBearer": []}])
                        self.assertTrue({"401", "403", "429"} <= op["responses"].keys())
            offer = paths["/api/autonomy/v1/corridors/{release_id}/{version}/purchase"][
                "post"
            ]
            self.assertIn("PAYMENT-REQUIRED", offer["responses"]["402"]["headers"])
            self.assertNotIn("200", offer["responses"])
            paid = paths["/api/autonomy/v1/corridor-purchases/{purchase_id}/artifact"][
                "get"
            ]
            self.assertTrue(
                {"200", "202", "402", "404", "503"} <= paid["responses"].keys()
            )
            self.assertIn("application/geo+json", paid["responses"]["200"]["content"])
            self.assertEqual(
                set(paid["responses"]["200"]["headers"]), {"ETag", "PAYMENT-RESPONSE"}
            )
            self.assertIn("Retry-After", paid["responses"]["202"]["headers"])
            actual = client.get("/api/autonomy/v1/corridor-purchases/missing/artifact")
            self.assertEqual(actual.status_code, 401)
            self.assertEqual(actual.json()["error"]["code"], "UNAUTHORIZED")

    def test_missing_capture_matches_advertised_response(self) -> None:
        with TemporaryDirectory() as tmp:
            settings = settings_at(Path(tmp))
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("fleet", "Fleet")
                key = store.issue_api_key(
                    tenant_id="fleet",
                    role="CONTRIBUTOR",
                    scopes=("captures:read",),
                    label="reader",
                )
            with TestClient(create_app(settings)) as client:
                root = "/api/autonomy/v1/captures/sessions"
                response = client.get(
                    root + "/missing", headers={"Authorization": f"Bearer {key.token}"}
                )
                self.assertEqual(response.status_code, 404)
                paths = client.get("/openapi.json").json()["paths"]
                self.assertIn(
                    str(response.status_code),
                    paths[root + "/{session_id}"]["get"]["responses"],
                )
