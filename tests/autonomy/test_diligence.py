"""Contract, privacy and CI regressions using isolated synthetic state."""

from __future__ import annotations

import json
import os
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from solders.pubkey import Pubkey

from qvet_autonomy.api.corridor_checkout import LocalCheckout
from qvet_autonomy.api.recovery import settings_at
from scripts.api_reference import TITLE, build, contract, verify_bundle
from scripts.autonomy_context import check_validator_steps
from scripts.ci_results import summary
from scripts.pilot_recovery import rehearse
from scripts.release_rehearsal import verify
from tests.autonomy.release_policy import POLICY, route
from tests.autonomy.test_corridor_checkout import LocalRpc

ROOT = Path(__file__).resolve().parents[2]


class DiligenceTests(unittest.TestCase):
    def test_legacy_directory_and_step_order(self) -> None:
        workflow = (ROOT / ".github/workflows/autonomy.yml").read_text()
        self.assertEqual(check_validator_steps(workflow), [])
        for old, new in [
            (".tmp/recovery", "${{ runner.temp }}/recovery"),
            ("matrix.proof == 'legacy'", "matrix.proof == 'protected'"),
            ('QVET_SBF_BOOTSTRAP: "1"', 'QVET_SBF_BOOTSTRAP: "0"'),
            ("python -m scripts.release_rehearsal", "echo"),
        ]:
            self.assertTrue(check_validator_steps(workflow.replace(old, new)))
        purchase = "pnpm test:marketplace:local --evidence-dir .tmp/ci-evidence"
        recovery = 'python -m scripts.release_rehearsal "$QVET_PILOT_RUN"'
        swapped = (
            workflow.replace(purchase, "REORDER")
            .replace(recovery, purchase)
            .replace("REORDER", recovery)
        )
        self.assertTrue(check_validator_steps(swapped))
        with TemporaryDirectory() as tmp:
            rpc = LocalRpc()
            reader = LocalCheckout(
                rpc,
                rpc.genesis,
                Pubkey.new_unique(),
                Pubkey.new_unique(),
                "http://127.0.0.1:8080",
            )
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "local read-only drill required"):
                rehearse(root, settings_at(root / "source"), reader, "/", {}, b"", "")
            self.assertFalse((root / "recovery").exists())
            with self.assertRaisesRegex(ValueError, "purchase.json"):
                verify(root)
            (root / "purchase.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "recovery/results.json"):
                verify(root)

    def test_offline_reference_tracks_every_operation(self) -> None:
        marker = uuid4().hex
        with (
            TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"QVET_PRIVATE_MARKER": marker}),
        ):
            root = Path(tmp) / "reference"
            build(root, contract())
            self.assertEqual(verify_bundle(root), len(POLICY))
            self.assertFalse(
                any(marker.encode() in f.read_bytes() for f in root.iterdir()),
                "private reference output",
            )
            data = json.loads((root / "openapi.json").read_bytes())
            text = unescape((root / TITLE).read_text(encoding="utf8"))
            self.assertNotIn("<script", text)
            for item in POLICY:
                method, path = route(item)
                op = data["paths"][path][method.lower()]
                ident = op["operationId"]
                self.assertEqual(text.count(f'href="#{ident}"'), 2)
                article = (
                    text.split(f'<article id="{ident}"')[1]
                    .split("</article>")[0]
                    .split("<details><summary>OpenAPI definition")[0]
                )
                self.assertIn(path, article)
                self.assertIn(
                    "Bearer · <code>" + item.scope + "</code>"
                    if item.scope
                    else "Public",
                    article,
                )
                for status, response in op["responses"].items():
                    row = article.split(f"<tr><td>{status}</td>")[1].split("</tr>")[0]
                    for header in response.get("headers", {}):
                        self.assertIn(header, row)
            extra = root / "other.txt"
            extra.write_text(marker)
            with self.assertRaises(ValueError):
                verify_bundle(root)
            extra.unlink()
            (root / TITLE).write_text(text + marker, encoding="utf8")
            with self.assertRaises(ValueError):
                verify_bundle(root)
            data["info"]["title"] = marker
            with self.assertRaises(ValueError):
                build(Path(tmp) / "changed", data)

    def test_job_summary_uses_actual_counts_and_commit(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            commit = "c" * 40
            with self.assertRaises(FileNotFoundError):
                summary("contracts", commit, "success", root)
            self.assertIn(
                "No checks ran", summary("contracts", commit, "skipped", root)
            )
            marker = uuid4().hex
            record = {
                "job": "contracts",
                "commit": commit,
                "tests": 7,
                "skips": 2,
                "failures": 0,
                "expected_failures": 0,
                "detail": marker,
            }
            (root / "suite.json").write_text(json.dumps(record))
            message = summary("contracts", commit, "success", root)
            self.assertTrue(
                "5 passed" in message
                and "2 skipped" in message
                and marker not in message
            )
            with self.assertRaises(ValueError):
                summary("contracts", "a" * 40, "success", root)
            (root / "suite.json").write_text(json.dumps(dict(record, failures=1)))
            with self.assertRaises(ValueError):
                summary("contracts", commit, "success", root)
            self.assertIn("1 failed", summary("contracts", commit, "failure", root))
