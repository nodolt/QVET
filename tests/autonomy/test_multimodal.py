import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if find_spec("scipy") is None or find_spec("numpy") is None:
    raise unittest.SkipTest(
        "install requirements-autonomy-research.txt for multimodal tests"
    )

import numpy as np

from qvet_autonomy.ingest.boreas_rt import decode_polar_rows
from qvet_autonomy.perception import synchrony
from qvet_autonomy.world.multimodal_release import (
    PAYLOADS,
    verify_release,
    write_manifest,
)


class SynchronyTests(unittest.TestCase):
    def test_release_requires_pinned_manifest_and_integrity_for_every_artifact(
        self,
    ) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in PAYLOADS:
                (root / name).write_bytes(name.encode())
            digest = write_manifest(root, {"reward_eligible": True})
            self.assertIs(verify_release(root, digest)["reward_eligible"], False)
            with self.assertRaises(ValueError):
                verify_release(root, "0" * 64)
            (root / "tracks.parquet").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_release(root, digest)

    def test_radar_chirp_is_not_a_radial_velocity_measurement(self) -> None:
        t_us = 1_750_000_000_000_001
        data = np.zeros((2, 500), dtype=np.uint8)
        for i in range(2):
            data[i, :8] = np.frombuffer((t_us + i).to_bytes(8, "little"), dtype="u1")
            data[i, 10] = i * 255
            data[i, 250] = 200
        scan = decode_polar_rows(data, t_us, range_offset_m=-0.31)
        self.assertEqual(scan.time_ns.tolist(), [t_us * 1000, (t_us + 1) * 1000])
        self.assertEqual(scan.chirp_up.tolist(), [False, True])
        self.assertIsNone(scan.radial_velocity_mps)
        self.assertEqual(scan.scan_end_ns, (t_us + 1) * 1000)
        self.assertAlmostEqual(float(scan.xyz_m[0, 0]), 239 * 0.0438 - 0.31)
        data[0, 10] = 2
        with self.assertRaises(ValueError):
            decode_polar_rows(data, t_us, range_offset_m=-0.31)

    def test_projects_at_each_return_time_instead_of_the_scan_midpoint(self) -> None:
        a, b = np.eye(4), np.eye(4)
        b[0, 3] = 10
        poses = synchrony.PoseWindow(
            np.array([1_000_000_000, 1_100_000_000]), np.stack([a, b])
        )
        points = poses.project(
            np.array([1_025_000_000, 1_075_000_000]),
            np.array([[1.0, 0, 0], [1.0, 0, 0]]),
            np.eye(4),
        )
        np.testing.assert_allclose(points[:, 0], [3.5, 8.5])

    def test_refuses_extrapolation_and_reflected_calibration(self) -> None:
        a, b = np.eye(4), np.eye(4)
        poses = synchrony.PoseWindow(
            np.array([1_000_000_000, 1_100_000_000]), np.stack([a, b])
        )
        with self.assertRaises(ValueError):
            poses.project(np.array([999_999_999]), np.zeros((1, 3)), np.eye(4))
        with self.assertRaises(ValueError):
            poses.project(
                np.array([1_000_000_000]), np.zeros((1, 3)), np.diag([-1.0, 1, 1, 1])
            )

    def test_does_not_reuse_slow_sensor_or_drop_unpaired_samples(self) -> None:
        pairs = synchrony.match_frames((8, 38), (10, 30, 40), tolerance_ns=5)
        self.assertEqual(pairs, ((8, 10), (None, 30), (38, 40)))
        self.assertEqual(synchrony.match_frames((8,), (), tolerance_ns=5), ((8, None),))
        self.assertEqual(
            synchrony.match_frames((), (10,), tolerance_ns=5), ((None, 10),)
        )

    def test_support_keeps_unknown_elevation_out_of_radar_geometry(self) -> None:
        result = synchrony.planar_support(
            np.array([[0.0, 0, 0], [8.0, 0, 0]]),
            np.array([[0.2, 0, 8], [3.0, 0, 1]]),
            radius_m=1,
        )
        np.testing.assert_array_equal(result, [0, -1])
