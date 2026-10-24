from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts import (
    BehaviorEventV1,
    MappingMissionV1,
    MobileObservationV1,
    MobilePoseV1,
    ObservationChunkV1,
    RewardQuoteV1,
    SettlementReceiptV1,
    WorldFeatureV1,
    WorldTileV1,
)
from qvet_autonomy.contracts._base import AutonomyContract


SCHEMA_ROOT = Path(__file__).resolve().parents[2] / "schemas" / "autonomy"


class AutonomyContractTests(unittest.TestCase):
    def build_contracts(self) -> tuple[AutonomyContract, ...]:
        pose = MobilePoseV1(
            session_id="sess_001",
            seq=4,
            device_monotonic_ns=1_000_000_000,
            utc_ns=1_800_000_000_000_000_000,
            utc_uncertainty_ns=1_000_000,
            utc_confidence=0.99,
            lat_deg=41.7151,
            lon_deg=44.8271,
            alt_m=480.0,
            position_confidence=0.98,
            orientation_enu_xyzw=(0.0, 0.0, 0.1, 0.995),
            orientation_confidence=0.96,
            velocity_enu_mps=(8.2, 0.1, 0.0),
            velocity_confidence=0.95,
            position_covariance_m2=(0.2, 0.0, 0.0, 0.2, 0.0, 0.5),
            orientation_covariance_rad2=(0.01, 0.0, 0.0, 0.01, 0.0, 0.02),
            source="gnss_imu_fusion",
        )
        chunk = ObservationChunkV1(
            session_id="sess_001",
            chunk_id="chunk_0001",
            sequence_start=1,
            sequence_end=20,
            capture_start_ns=1_800_000_000_000_000_000,
            capture_end_ns=1_800_000_001_000_000_000,
            sensor_config_hash="sha256:abc",
            firmware_version="mobile/0.1.0",
            codec="raw-json",
            checksum_sha256="a" * 64,
            payload_base64="eyJyYWRhciI6W119",
            uncompressed_size_bytes=18,
            compressed_size_bytes=18,
            confidence=1.0,
        )
        observation = MobileObservationV1(
            session_id="sess_001",
            observation_id="obs_001",
            time_ns=1_800_000_000_500_000_000,
            pose_ref="pose_004",
            pose_confidence=0.98,
            sensor_id="RADAR-MOBILE-FRONT",
            coordinate_frame="device_body",
            radar_frame_ref="rf_004",
            radar_confidence=0.95,
            clock_confidence=0.99,
            quality_confidence=0.95,
        )
        feature = WorldFeatureV1(
            feature_id="feature_001",
            feature_type="curb",
            coordinate_frame="local_enu",
            geometry_xyz_m=((0.0, 0.0, 0.0), (10.0, 0.3, 0.0)),
            first_seen_ns=1_799_000_000_000_000_000,
            last_seen_ns=1_800_000_000_000_000_000,
            observation_count=14,
            confidence=0.93,
            status="PUBLISHED",
            source_session_ids=("sess_001",),
            source_chunk_ids=("chunk_0001",),
        )
        tile = WorldTileV1(
            tile_id="h3:8928308280fffff",
            version=2,
            parent_version=1,
            produced_at_ns=1_800_000_002_000_000_000,
            observation_from_ns=1_799_000_000_000_000_000,
            observation_to_ns=1_800_000_000_000_000_000,
            coordinate_frame="WGS84_ENU",
            features=(feature,),
            freshness_score=0.92,
            latest_useful_observation_ns=1_800_000_000_000_000_000,
            confidence=0.93,
            source_count=1,
            pipeline_version="autonomy/0.1.0",
            input_session_ids=("sess_001",),
            input_chunk_ids=("chunk_0001",),
        )
        event = BehaviorEventV1(
            event_id="0123456789abcdef",
            event_type="STOP",
            start_time_ns=1_800_000_000_000_000_000,
            end_time_ns=1_800_000_001_000_000_000,
            position_enu_m=(1.25, 2.0, 0.0),
            confidence=0.91,
            metrics={
                "peak_accel_mps2": 0.0,
                "speed_delta_mps": 0.0,
                "yaw_change_rad": 0.0,
                "duration_s": 1.0,
            },
            session_id="sess_001",
            chunk_ids=("chunk_0001",),
            algorithm_version="behavior-rules/1.0.0",
        )
        mission = MappingMissionV1(
            mission_id="m" * 32,
            campaign_id="cmp_001",
            target_h3_cells=("8928308280fffff",),
            valid_from_ns=1_800_000_000_000_000_000,
            valid_until_ns=1_800_086_400_000_000_000,
            minimum_quality=0.8,
            currency="USDC",
            budget_atomic=50_000_000,
            max_bounty_atomic=2_500_000,
            status="OPEN",
            created_at_ns=1_799_999_000_000_000_000,
        )
        reward = RewardQuoteV1(
            reward_quote_id="q" * 32,
            contribution_id="c" * 32,
            mission_id="m" * 32,
            session_id="sess_001",
            chunk_ids=("chunk_0001",),
            currency="USDC",
            coverage_score=0.9,
            freshness_multiplier=1.3,
            quality_score=0.94,
            amount_atomic=1_840_000,
            pricing_version="reward/1.0.0",
            created_at_ns=1_800_000_100_000_000_000,
            expires_at_ns=1_800_003_600_000_000_000,
        )
        receipt = SettlementReceiptV1(
            settlement_id="s" * 32,
            contribution_id="c" * 32,
            campaign_id="cmp_001",
            mission_id="m" * 32,
            recipient="Recipient11111111111111111111111111111111",
            mint="UsdcMint111111111111111111111111111111111",
            amount_atomic=1_840_000,
            network="solana-devnet",
            transaction_signature="3" * 88,
            confirmation_status="CONFIRMED",
            submitted_at_ns=1_800_000_100_000_000_000,
            confirmed_at_ns=1_800_000_101_000_000_000,
            idempotency_key="settlement:set_001",
        )
        return pose, chunk, observation, tile, event, mission, reward, receipt

    def test_contracts_round_trip_and_validate_against_published_schemas(self) -> None:
        schema_names = (
            "qvet.mobile_pose.v1.json",
            "qvet.observation_chunk.v1.json",
            "qvet.mobile_observation.v1.json",
            "qvet.world_tile.v1.json",
            "qvet.behavior_event.v1.json",
            "qvet.mission.v1.json",
            "qvet.reward_quote.v1.json",
            "qvet.settlement_receipt.v1.json",
        )
        for contract, schema_name in zip(self.build_contracts(), schema_names):
            encoded = contract.to_json()
            restored = type(contract).from_json(encoded)
            self.assertEqual(restored, contract)
            schema = json.loads((SCHEMA_ROOT / schema_name).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            Draft202012Validator(schema).validate(contract.to_dict())

    def test_missing_pose_and_radar_references_require_zero_confidence(self) -> None:
        pose = MobilePoseV1(
            session_id="sess_missing",
            seq=1,
            device_monotonic_ns=10,
            utc_ns=None,
            utc_uncertainty_ns=None,
            utc_confidence=0.0,
            lat_deg=None,
            lon_deg=None,
            alt_m=None,
            position_confidence=0.0,
            orientation_enu_xyzw=None,
            orientation_confidence=0.0,
            velocity_enu_mps=None,
            velocity_confidence=0.0,
            position_covariance_m2=None,
            orientation_covariance_rad2=None,
            source="imu_only",
        )
        observation = MobileObservationV1(
            session_id="sess_missing",
            observation_id="obs_missing",
            time_ns=10,
            pose_ref=None,
            pose_confidence=0.0,
            sensor_id="RADAR-MOBILE-FRONT",
            coordinate_frame="device_body",
            radar_frame_ref=None,
            radar_confidence=0.0,
            clock_confidence=0.0,
            quality_confidence=0.0,
        )
        self.assertIsNone(pose.to_dict()["lat_deg"])
        self.assertIsNone(observation.to_dict()["radar_frame_ref"])
        with self.assertRaisesRegex(ValueError, "radar_frame_ref"):
            MobileObservationV1(
                session_id="sess_missing",
                observation_id="obs_invalid",
                time_ns=10,
                pose_ref=None,
                pose_confidence=0.0,
                sensor_id="RADAR-MOBILE-FRONT",
                coordinate_frame="device_body",
                radar_frame_ref=None,
                radar_confidence=0.5,
                clock_confidence=0.0,
                quality_confidence=0.0,
            )

    def test_world_tile_rejects_invalid_feature_entries_without_data_loss(self) -> None:
        tile = self.build_contracts()[3]
        self.assertIsInstance(tile, WorldTileV1)
        payload = tile.to_dict()
        features = payload["features"]
        self.assertIsInstance(features, list)
        features.append("invalid-feature")

        with self.assertRaisesRegex(TypeError, "feature"):
            WorldTileV1.from_dict(payload)

    def test_money_uses_integer_atomic_units(self) -> None:
        _, _, _, _, _, mission, reward, receipt = self.build_contracts()
        self.assertEqual(reward.amount_atomic, 1_840_000)
        self.assertEqual(receipt.amount_atomic, 1_840_000)
        self.assertEqual(mission.max_bounty_atomic, 2_500_000)
        with self.assertRaisesRegex(TypeError, "integer atomic"):
            RewardQuoteV1.from_dict(
                {
                    "schema": "qvet.reward_quote/1",
                    "schema_version": 1,
                    "reward_quote_id": "rq_bad",
                    "contribution_id": "contrib_bad",
                    "mission_id": "mis_001",
                    "currency": "USDC",
                    "coverage_score": 1.0,
                    "freshness_multiplier": 1.0,
                    "quality_score": 1.0,
                    "amount_atomic": 1.5,
                    "pricing_version": "reward/1",
                    "expires_at_ns": 20,
                }
            )

    def test_mobile_pose_covariance_diagonal_validation(self) -> None:
        pose, _, _, _, _, _, _, _ = self.build_contracts()
        self.assertIsNotNone(pose.position_covariance_m2)

        # Negative zz variance (index 5) must raise ValueError
        with self.assertRaisesRegex(ValueError, "position_covariance_m2 diagonal values must be non-negative"):
            MobilePoseV1(
                session_id="sess_cov",
                seq=1,
                device_monotonic_ns=100,
                utc_ns=None,
                utc_uncertainty_ns=None,
                utc_confidence=0.0,
                lat_deg=None,
                lon_deg=None,
                alt_m=None,
                position_confidence=0.0,
                orientation_enu_xyzw=None,
                orientation_confidence=0.0,
                velocity_enu_mps=None,
                velocity_confidence=0.0,
                position_covariance_m2=(0.1, 0.0, 0.0, 0.1, 0.0, -0.05),
                orientation_covariance_rad2=None,
                source="test",
            )

        # Negative xx variance (index 0) must raise ValueError
        with self.assertRaisesRegex(ValueError, "orientation_covariance_rad2 diagonal values must be non-negative"):
            MobilePoseV1(
                session_id="sess_cov",
                seq=1,
                device_monotonic_ns=100,
                utc_ns=None,
                utc_uncertainty_ns=None,
                utc_confidence=0.0,
                lat_deg=None,
                lon_deg=None,
                alt_m=None,
                position_confidence=0.0,
                orientation_enu_xyzw=None,
                orientation_confidence=0.0,
                velocity_enu_mps=None,
                velocity_confidence=0.0,
                position_covariance_m2=None,
                orientation_covariance_rad2=(-0.01, 0.0, 0.0, 0.01, 0.0, 0.02),
                source="test",
            )


if __name__ == "__main__":
    unittest.main()
