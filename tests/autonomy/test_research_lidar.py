from __future__ import annotations

import unittest

import numpy as np

from qvet_autonomy.ingest.boreas_lidar import decode_sweep, read_poses


class BoreasLidarTests(unittest.TestCase):
    def test_preserves_return_time_and_projects_sensor_pose_without_fake_doppler(
        self,
    ) -> None:
        poses = read_poses(
            b"GPSTime,easting,northing,altitude,vel_east,vel_north,vel_up,roll,pitch,heading\n1606417097502930,20,10,0,0,0,0,0,0,1.5707963267948966\n"
        )
        pose = poses[0]
        raw = np.array(
            [[2, 3, 1, 10, 0, -0.05], [1, 0, 0, 11, 0, 0.05]], dtype="<f4"
        ).tobytes()
        sweep = decode_sweep(raw, pose.timestamp_us)
        self.assertEqual(sweep.timestamp_ns, 1606417097502930000)
        np.testing.assert_allclose(sweep.relative_seconds, [-0.05, 0.05], atol=1e-7)
        np.testing.assert_allclose(
            pose.project(sweep.xyz_m), [[23, 8, 1], [20, 9, 0]], atol=1e-7
        )
        self.assertIsNone(sweep.radial_velocity_mps)

    def test_rejects_partial_point_records(self) -> None:
        with self.assertRaisesRegex(ValueError, "six-field"):
            decode_sweep(b"x" * 25, 1)
