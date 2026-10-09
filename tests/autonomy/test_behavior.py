from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.behavior.classifiers import classify_behavior
from qvet_autonomy.behavior.extractor import extract_behavior
from qvet_autonomy.behavior.kinematics import KinematicSample, compute_kinematics
from qvet_autonomy.localization.pose import InterpolatedPose
from qvet_autonomy.replay.fixture import _motion_state, generate_deterministic_fixture


SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "schemas"
    / "autonomy"
    / "qvet.behavior_event.v1.json"
)


def _pose(index: int, speed_mps: float, yaw_rad: float) -> InterpolatedPose:
    time_ns = 1_800_000_000_000_000_000 + index * 500_000_000
    north_m = index * 2.0
    return InterpolatedPose(
        time_ns=time_ns,
        lat_deg=41.7151 + north_m / 111_320.0,
        lon_deg=44.8271,
        alt_m=480.0,
        orientation_enu_xyzw=(
            0.0,
            0.0,
            math.sin(yaw_rad / 2.0),
            math.cos(yaw_rad / 2.0),
        ),
        velocity_enu_mps=(0.0, speed_mps, 0.0),
        confidence=1.0,
    )


def _samples(
    values: tuple[tuple[float, float, float], ...],
) -> tuple[KinematicSample, ...]:
    return tuple(
        KinematicSample(
            time_ns=index * 500_000_000,
            position_enu_m=(0.0, float(index), 0.0),
            speed_mps=speed,
            longitudinal_accel_mps2=acceleration,
            lateral_accel_mps2=speed * yaw_rate,
            yaw_rad=yaw_rate * index * 0.5,
            yaw_rate_rps=yaw_rate,
            confidence=1.0,
        )
        for index, (speed, acceleration, yaw_rate) in enumerate(values)
    )


class BehaviorKinematicsTests(unittest.TestCase):
    def test_fixture_motion_derivatives_are_physically_consistent(self) -> None:
        step_s = 0.0001
        for time_s in (1.0, 3.0, 6.0, 8.0, 9.0, 10.5):
            before = _motion_state(time_s - step_s)
            state = _motion_state(time_s)
            after = _motion_state(time_s + step_s)
            speed_derivative = (after.speed_mps - before.speed_mps) / (
                2.0 * step_s
            )
            yaw_derivative = (after.yaw_rad - before.yaw_rad) / (
                2.0 * step_s
            )
            east_velocity = (after.east_m - before.east_m) / (2.0 * step_s)
            north_velocity = (after.north_m - before.north_m) / (2.0 * step_s)

            self.assertAlmostEqual(
                speed_derivative,
                state.acceleration_mps2,
                places=5,
            )
            self.assertAlmostEqual(yaw_derivative, state.yaw_rate_rps, places=5)
            self.assertAlmostEqual(
                east_velocity,
                state.speed_mps * math.sin(state.yaw_rad),
                places=5,
            )
            self.assertAlmostEqual(
                north_velocity,
                state.speed_mps * math.cos(state.yaw_rad),
                places=5,
            )

        self.assertEqual(_motion_state(1.0).acceleration_mps2, 6.0)
        self.assertEqual(_motion_state(6.0).acceleration_mps2, -6.0)

    def test_kinematics_are_smoothed_and_deterministic(self) -> None:
        poses = tuple(
            _pose(index, float(index * 2), float(index) * 0.1)
            for index in range(5)
        )

        samples = compute_kinematics(poses)

        self.assertEqual(samples, compute_kinematics(poses))
        self.assertEqual(len(samples), 5)
        self.assertAlmostEqual(samples[2].speed_mps, 4.0, places=6)
        self.assertAlmostEqual(
            samples[2].longitudinal_accel_mps2, 4.0, places=6
        )
        self.assertAlmostEqual(samples[2].yaw_rate_rps, 0.2, places=6)
        self.assertAlmostEqual(samples[2].lateral_accel_mps2, 0.8, places=6)


class BehaviorClassifierTests(unittest.TestCase):
    def test_stop_requires_two_seconds_below_threshold(self) -> None:
        values = ((0.1, 0.0, 0.0),) * 6
        events = classify_behavior(_samples(values))
        self.assertEqual(tuple(event.event_type for event in events), ("STOP",))
        self.assertGreaterEqual(events[0].metrics["duration_s"], 2.0)

    def test_acceleration_requires_sustained_threshold(self) -> None:
        values = ((2.0, 1.4, 0.0),) * 4
        events = classify_behavior(_samples(values))
        self.assertEqual(
            tuple(event.event_type for event in events), ("ACCELERATE",)
        )
        self.assertGreaterEqual(events[0].metrics["peak_accel_mps2"], 1.2)

    def test_deceleration_flags_high_severity_braking(self) -> None:
        values = ((8.0, -4.0, 0.0),) * 4
        events = classify_behavior(_samples(values))
        self.assertEqual(
            tuple(event.event_type for event in events), ("DECELERATE",)
        )
        self.assertEqual(events[0].metrics["high_severity_braking"], 1.0)

    def test_turn_requires_sustained_yaw_and_heading_change(self) -> None:
        values = ((5.0, 0.0, 0.2),) * 6
        events = classify_behavior(_samples(values))
        self.assertEqual(tuple(event.event_type for event in events), ("TURN",))
        self.assertGreaterEqual(events[0].metrics["yaw_change_rad"], 0.35)
        self.assertAlmostEqual(events[0].metrics["turn_radius_m"], 25.0)


class BehaviorExtractionTests(unittest.TestCase):
    def test_fixture_extracts_schema_valid_events_with_private_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            fixture = generate_deterministic_fixture(
                capture, duration_s=10.0, seed=42
            )

            result = extract_behavior(capture)
            repeated = extract_behavior(capture)

            schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
            validator = Draft202012Validator(schema)
            self.assertEqual(result, repeated)
            self.assertGreater(len(result.events), 0)
            self.assertGreater(len(result.profiles), 0)
            for event in result.events:
                validator.validate(event.to_dict())
                self.assertEqual(event.session_id, fixture.session_id)
                self.assertGreater(len(event.chunk_ids), 0)
                self.assertEqual(event.algorithm_version, "behavior-rules/1.0.0")
                serialized = json.dumps(event.to_dict()).lower()
                for private_key in ("driver", "vin", "mac_address"):
                    self.assertNotIn(private_key, serialized)
            for profile in result.profiles:
                self.assertNotIn("session", profile.to_dict())
                self.assertNotIn("contributor", profile.to_dict())

    def test_extract_behavior_cli_writes_events_profiles_and_json_counts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            output = Path(directory) / "behavior.json"
            generate_deterministic_fixture(capture, duration_s=10.0, seed=9)

            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "extract-behavior",
                    "--input",
                    str(capture),
                    "--output",
                    str(output),
                    "--json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            counts = json.loads(completed.stdout)
            self.assertEqual(
                set(counts), {"STOP", "ACCELERATE", "DECELERATE", "TURN"}
            )
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema"], "qvet.behavior_extraction/1")
            self.assertEqual(len(payload["events"]), sum(counts.values()))
            self.assertGreater(len(payload["profiles"]), 0)


if __name__ == "__main__":
    unittest.main()
