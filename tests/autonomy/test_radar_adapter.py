from __future__ import annotations

import unittest

from qvet_autonomy.perception.radar_adapter import QvetRadarAdapter
from qvet_demo.perception.radar.models import RadarFrame, RadarPoint


class RadarAdapterTests(unittest.TestCase):
    def test_adapter_converts_existing_radar_frame_to_si_cartesian_points(self) -> None:
        raw = RadarFrame(
            timestamp_us=1_250_000,
            points=(
                RadarPoint.from_cartesian(
                    12.5,
                    -3.0,
                    0.8,
                    radial_velocity_mps=-4.25,
                    rcs_dbsm=7.5,
                    snr_db=18.0,
                ),
            ),
        )
        adapter = QvetRadarAdapter(sensor_id="RADAR-MOBILE-FRONT")

        frame = adapter.convert(raw, frame_seq=7)

        self.assertEqual(frame.sensor_id, "RADAR-MOBILE-FRONT")
        self.assertEqual(frame.sensor_time_ns, 1_250_000_000)
        self.assertEqual(frame.coordinate_frame, "radar_sensor")
        self.assertEqual(len(frame.points), 1)
        self.assertAlmostEqual(frame.points[0].x_m, 12.5)
        self.assertAlmostEqual(frame.points[0].y_m, -3.0)
        self.assertAlmostEqual(frame.points[0].z_m, 0.8)
        self.assertAlmostEqual(frame.points[0].radial_velocity_mps, -4.25)


if __name__ == "__main__":
    unittest.main()
