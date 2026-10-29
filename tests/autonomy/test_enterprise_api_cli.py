from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.api.store import EnterpriseStore


class EnterpriseApiCliTests(unittest.TestCase):
    def test_bootstraps_tenant_device_and_scoped_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(os.environ)
            environment["QVET_AUTONOMY_STATE_DIR"] = directory
            self._run(environment, "create-tenant", "tenant-a", "Tenant A")
            self._run(environment, "register-device", "tenant-a", "device-a")
            credential_path = Path(directory) / "device-key.json"
            self._run(
                environment,
                "issue-key",
                "tenant-a",
                "CONTRIBUTOR",
                "captures:read,captures:write",
                "device",
                "--output",
                str(credential_path),
            )
            payload = json.loads(credential_path.read_text(encoding="utf-8"))
            root = Path(directory)
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "captures"
            ) as store:
                principal = store.authenticate(payload["token"])

            self.assertEqual(principal.tenant_id, "tenant-a")
            self.assertEqual(principal.role, "CONTRIBUTOR")
            self.assertEqual(
                principal.scopes, frozenset(("captures:read", "captures:write"))
            )

    def _run(
        self, environment: dict[str, str], *arguments: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "qvet_autonomy.api", *arguments],
            cwd=Path(__file__).resolve().parents[2],
            env=environment,
            text=True,
            capture_output=True,
            check=True,
        )
