from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from qvet_autonomy.world.target_change import compare_target
from scripts.corridor_consumer import PinnedRelease, target_evidence_summary
from scripts.replay_ray_evidence import project_timed_points
from scripts.target_change_benchmark import cases, export_example, packet


class TargetChangeTests(unittest.TestCase):
    def test_radar_ray_keeps_the_displaced_sensor_origin(self) -> None:
        first, last = np.eye(4), np.eye(4)
        last[0, 3] = 1.0
        rays = project_timed_points(
            np.array([[7.0, 0.0, 0.0]]),
            np.array([-0.05]),
            1_100_000,
            {1_000_000: first, 1_100_000: last},
            np.zeros(3),
            sensor_origin=np.array([2.0, 0.0, 0.0]),
            sensor_code=2,
        )
        np.testing.assert_allclose(rays, [[2.5, 0.0, 0.0, 7.5, 0.0, 0.0, 2.0]])

    def test_held_out_faults_do_not_turn_into_target_changes(self) -> None:
        for case in cases:
            with self.subTest(case=case.name):
                result = compare_target(packet(case))
                if case.name == "static-mount":
                    self.assertIn(
                        result["decision"], ("observed_unchanged", "alignment_suspect")
                    )
                else:
                    self.assertEqual(result["decision"], case.expected)
                if case.name == "drift-and-change":
                    self.assertGreater(result["displacement_bounds_m"][0][0], 0.75)
                if case.name == "straight-clock":
                    self.assertIn("timing_translation_confounded", result["reasons"])

    def test_outdated_target_is_not_refreshed_by_current_controls(self) -> None:
        case = next(item for item in cases if item.name == "stale")
        result = compare_target(packet(case))
        self.assertIn("stale_target_observations", result["reasons"])
        self.assertEqual(result["independent_support"], 0)

    def test_switched_calibrations_are_kept_as_separate_commitments(self) -> None:
        case = next(item for item in cases if item.name == "drift-and-change")
        result = compare_target(packet(case))
        calibrations = {item["calibration_sha256"] for item in result["provenance"]}
        self.assertEqual(len(calibrations), 3)

    def test_same_returns_relabelled_as_another_visit_are_not_independent(self) -> None:
        case = next(item for item in cases if item.name == "reused-look")
        result = compare_target(packet(case))
        self.assertEqual(result["independent_support"], 1)

    def test_consumer_recomputes_only_pinned_comparisons_without_returning_raw_inputs(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "releases"
            digests = export_example(base)
            before, after = (
                PinnedRelease(
                    n,
                    json.loads((base / f"v{n}-manifest.json").read_bytes()),
                    (base / f"v{n}.geojson").read_bytes(),
                )
                for n in (1, 2)
            )
            wire = (base / "drift-and-change.json").read_bytes()
            args = (
                "target-fixture",
                before,
                after,
                (-123.0, 37.0, -122.0, 38.0),
                15_000_000_000,
                5_000_000_000,
            )
            output = target_evidence_summary(wire, digests["drift-and-change"], *args)
            self.assertEqual(output["decision"], "supported_change")
            self.assertNotIn("synthetic-rig", json.dumps(output))
            self.assertNotIn("readings", json.dumps(output))
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                target_evidence_summary(wire + b" ", digests["drift-and-change"], *args)
            other = json.loads(wire)
            other["artifacts"][0] = "f" * 64
            rebound = json.dumps(other).encode()
            with self.assertRaisesRegex(ValueError, "pinned releases"):
                target_evidence_summary(
                    rebound, hashlib.sha256(rebound).hexdigest(), *args
                )
