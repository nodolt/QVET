"""Exercise the offline consumer on capture bytes, including hostile aliases."""

from __future__ import annotations

import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from qvet_autonomy.perception.reflector_presence import Proof
from scripts.corridor_consumer import (
    PinnedRelease,
    inspect_landmarks,
    reflector_summary,
)
from scripts.reflector_benchmark import CASES, EXTENT, Scene, trial
from scripts.reflector_study import FAMILIES, summarize


class ReflectorTests(unittest.TestCase):
    def test_paired_gain_preserves_incumbent_and_invalid_rows(self) -> None:
        rows: list[dict[str, object]] = []
        with tempfile.TemporaryDirectory() as temp:
            for name in ("true", "six_cm", "outside", "alias"):
                row = trial(
                    Path(temp) / name,
                    FAMILIES[name][1],
                    541,
                    list(FAMILIES).index(name),
                )
                rows.append({"seed": 541, "case": name, **row})
        self.assertEqual(rows[1]["reason"], "uncertainty exceeds tolerance")
        self.assertEqual(rows[1]["paired_reason"], "confirmed")
        self.assertEqual(rows[2]["paired"], "unresolved")
        self.assertEqual(rows[3]["paired_reason"], "replayed radar samples")
        report = summarize(rows)
        self.assertEqual(report["matched"], 1)
        methods = report["methods"]
        assert isinstance(methods, dict)
        self.assertEqual(methods["paired"]["geometry"]["precision"], [2, 2])
        self.assertEqual(methods["paired"]["geometry"]["coverage"], [2, 4])
        self.assertEqual(methods["paired"]["matched_geometry"]["coverage"], [1, 4])
        self.assertEqual(methods["array"]["geometry"]["recall"], [1, 2])
        with self.assertRaisesRegex(ValueError, "no common positive coverage"):
            summarize(rows[2:])

    def test_replacement_matches_geometry_without_identity_or_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("true", "swap", "replica", "alias", "clock"):
                with self.subTest(name=name):
                    row = trial(
                        root / name, CASES[name][1], 103, list(CASES).index(name)
                    )
                    self.assertEqual(
                        row["paired"],
                        "confirmed" if name in {"true", "swap"} else "unresolved",
                    )
                    for field in ("identity", "delivery"):
                        outcome = row[field]
                        assert isinstance(outcome, dict)
                        self.assertEqual(outcome["result"], "unresolved")

    def test_true_and_adversarial_revisits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            for name, reason in (
                ("true", "confirmed"),
                ("neighbor", "insufficient simultaneous views"),
                ("replica", "uncertainty exceeds tolerance"),
                ("occluded", "insufficient simultaneous views"),
                ("clock", "clock outside 5 ms"),
                ("same_rig", "no independent remount"),
                ("alias", "replayed radar samples"),
            ):
                with self.subTest(name=name):
                    row = trial(Path(temp) / name, CASES[name][1], 42, 0)
                    self.assertEqual(row["reason"], reason)
                    self.assertEqual(
                        row["array"], "confirmed" if name == "true" else "unresolved"
                    )
                    if name in ("neighbor", "replica"):
                        self.assertEqual(row["nearest"], "confirmed")

    def test_consumer_pins_release_calibration_and_capture(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "example"
            trial(root, Scene(), 42, 0)
            pin = PinnedRelease(
                1,
                json.loads((root / "v1-manifest.json").read_bytes()),
                (root / "v1.geojson").read_bytes(),
            )
            survey = root / "survey.json"
            manifest = json.loads((root / "v1-manifest.json").read_bytes())
            for key, value in (
                ("version", True),
                ("artifact_bytes", float(len(pin.artifact))),
                ("feature_count", 3.0),
                ("artifact_sha256", "0" * 64),
            ):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    inspect_landmarks(
                        {**manifest, key: value}, pin.artifact, "reflectors", 1, EXTENT
                    )
            raw = survey.read_bytes()
            proof = Proof.model_validate_json(raw)

            def read(data: bytes) -> dict[str, object]:
                return reflector_summary(
                    root, sha256(data).hexdigest(), "reflectors", pin, EXTENT
                )

            changed = (
                proof.model_copy(update={"artifact_sha256": "0" * 64})
                .model_dump_json()
                .encode()
            )
            survey.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                read(raw)
            with self.assertRaisesRegex(ValueError, "pinned release"):
                read(changed)
            for field, value in (
                ("measured_xyz_and_doppler", False),
                ("lever_bound_m", 0.25),
            ):
                updated = proof.after.model_copy(update={field: value})
                changed = (
                    proof.model_copy(update={"after": updated})
                    .model_dump_json()
                    .encode()
                )
                survey.write_bytes(changed)
                self.assertEqual(read(changed)["array"], "unresolved")
            survey.write_bytes(raw)
            (root / "after.mcap").write_bytes((root / "before.mcap").read_bytes())
            with self.assertRaisesRegex(ValueError, "commitment mismatch"):
                read(raw)
