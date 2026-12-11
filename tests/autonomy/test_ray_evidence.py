from __future__ import annotations

import unittest

import numpy as np

from qvet_autonomy.ingest.boreas_lidar import LidarSweep
from qvet_autonomy.world.ray_evidence import classify, decode_batch, encode_batch
from scripts.replay_ray_evidence import project_rays


class RayEvidenceTests(unittest.TestCase):
    def test_projection_uses_only_bracketed_returns_before_midpoint(self) -> None:
        sweep = LidarSweep(1_000_000, np.array([[1.0, 0.0, 0.0]]), np.array([-0.0002]))
        first = np.eye(4)
        last = np.eye(4)
        angle = 0.1
        last[:2, :2] = ((np.cos(angle), -np.sin(angle)), (np.sin(angle), np.cos(angle)))
        last[0, 3] = 0.004
        result = project_rays(sweep, {600: first, 1000: last}, np.zeros(3))
        np.testing.assert_allclose(result[0, :3], [0.002, 0, 0], atol=1e-12)
        np.testing.assert_allclose(
            result[0, 3:6],
            [0.002 + np.cos(angle / 2), np.sin(angle / 2), 0],
            atol=1e-10,
        )
        self.assertEqual(
            project_rays(sweep, {600: first, 1200: last}, np.zeros(3)).shape, (0, 7)
        )

    def test_only_measured_lidar_supports_free_space_in_front_of_hit(self) -> None:
        targets = np.array([[0, 0, 0, 1, 1, 1, 0.10]], dtype=np.float64)
        rays = np.array(
            [
                [-2, 0.5, 0.5, 2, 0.5, 0.5, 1],
                [-2, 0.5, 0.5, -1, 0.5, 0.5, 1],
                [-2, 0.5, 0.5, 0.5, 0.5, 0.5, 1],
                [-2, 0, 0.5, 2, 0, 0.5, 1],
                [-2, 0.5, 0.5, 2, 0.5, 0.5, 2],
                [-2, 0.5, 0.5, 0.5, 0.5, 0.5, 2],
                [-2, 0.5, 0.5, 0.5, 0.5, 0.5, 0],
                [-2, 0.5, 0.5, 120, 0.5, 0.5, 1],
                [-2, 0.5, 0.5, np.nan, 0.5, 0.5, 1],
                [0.5, 0.5, 0.5, 2, 0.5, 0.5, 1],
                [-2, 0.5, 0.5, 0.96, 0.5, 0.5, 1],
                [-2, 0.5, 0.5, 1.01, 0.5, 0.5, 1],
            ],
            dtype=np.float64,
        )
        self.assertEqual(
            classify(rays, targets).ravel().tolist(),
            [2, 3, 1, 0, 0, 4, 0, 5, 5, 0, 5, 5],
        )

    def test_negative_coordinates_and_wire_shape(self) -> None:
        target = np.array([[-3, -2, -1, -2, -1, 0, 0.20]], dtype=np.float64)
        rays = np.array([[-5, -1.5, -0.5, -1.5, -1.5, -0.5, 1]], dtype=np.float64)
        raw = encode_batch(rays, target)
        decoded = decode_batch(raw)
        self.assertEqual(classify(*decoded).tolist(), [[2]])
        for invalid in (raw + b"\0", raw[:-1], b"bad"):
            with self.assertRaises(ValueError):
                decode_batch(invalid)
        self.assertEqual(classify(rays[:0], target).shape, (0, 1))
        with self.assertRaises(ValueError):
            classify(rays, np.array([[-3, -2, -1, -2, -1, 0, 0.51]]))
