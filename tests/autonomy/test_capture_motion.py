import unittest
from dataclasses import replace

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.perception.capture_motion import estimate_capture_motion
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.records import ImuSampleV1
from qvet_autonomy.replay.session_reader import SessionEvent


class CaptureMotionTests(unittest.TestCase):
    def test_capture_estimates_use_initial_pose_and_abstain_after_imu_loss(
        self,
    ) -> None:
        start = 1_000_000_000
        first = MobilePoseV1(
            session_id="capture",
            seq=1,
            device_monotonic_ns=0,
            utc_ns=start,
            utc_uncertainty_ns=100,
            utc_confidence=1.0,
            lat_deg=14.0,
            lon_deg=25.0,
            alt_m=0.0,
            position_confidence=1.0,
            orientation_enu_xyzw=(0.0, 0.0, 0.0, 1.0),
            orientation_confidence=1.0,
            velocity_enu_mps=(1.0, 0.0, 0.0),
            velocity_confidence=1.0,
            position_covariance_m2=None,
            orientation_covariance_rad2=None,
            source="test-ins",
        )
        events = []
        for i in range(21):
            offset = i * 5_000_000
            stamp = start + offset
            imu = ImuSampleV1(
                session_id="capture",
                seq=i,
                device_monotonic_ns=offset,
                utc_ns=stamp,
                coordinate_frame="device_body",
                acceleration_mps2=(2.0, 0.0, 9.80665),
                acceleration_confidence=1.0,
                angular_velocity_rps=(0.0, 0.0, 0.0),
                angular_velocity_confidence=1.0,
            )
            events.append(
                SessionEvent(
                    "/qvet/imu", imu.schema, stamp, stamp, i, imu.to_dict(), b""
                )
            )
        for i, (topic, stamp) in enumerate(
            (("/qvet/radar", start + 100_000_000), ("/qvet/lidar", start + 200_000_000))
        ):
            events.append(SessionEvent(topic, "", stamp, stamp, 21 + i, {}, b""))
        future = replace(
            first, seq=2, utc_ns=start + 50_000_000, velocity_enu_mps=(99.0, 0.0, 0.0)
        )
        result = estimate_capture_motion(
            events, ((start, first), (start + 50_000_000, future)), RigidTransform()
        )
        estimates = result["estimates"]
        self.assertEqual(estimates[0]["status"], "estimated")
        self.assertAlmostEqual(estimates[0]["vehicle_displacement_enu_m"][0], 0.11)
        self.assertEqual(estimates[1]["status"], "imu_gap")
        self.assertIsNone(estimates[1]["vehicle_displacement_enu_m"])
