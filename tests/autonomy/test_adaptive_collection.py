from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

import h3
from fastapi.testclient import TestClient

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.health import HEALTH_MAX_AGE_NS, analyze_health
from qvet_autonomy.collection.planner import Opportunity, plan_collection
from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.replay.session_reader import SessionEvent
from scripts.solana.test_capture_marketplace import BASE_LAT_DEG, BASE_LON_DEG, prepare

from .test_enterprise_api import _auth, _settings


class AdaptiveCollectionTests(unittest.TestCase):
    def test_planner_prioritizes_new_coverage_without_exceeding_limits(self) -> None:
        now = 43_200_000_000_000
        offers = (
            Opportunity("redundant", "A", now, 10_000, 25),
            Opportunity("large-new", "B", now, 10_000, 150),
            Opportunity("small-new", "C", now, 8_000, 50),
            Opportunity("same-cell", "C", now, 7_000, 50),
            Opportunity("outside", "D", now, 10_000, 1),
        )
        plan = plan_collection(
            offers,
            target_cells=("A", "B", "C"),
            baseline={"A": (now - 1_000_000_000, 10_000)},
            minimum_quality_bps=2000,
            bounty_atomic=3000,
            now_ns=now,
            byte_budget=140,
            spend_budget_atomic=900,
        )
        self.assertEqual([item.opportunity_id for item in plan.selected], ["small-new"])
        self.assertEqual((plan.total_bytes, plan.estimated_atomic), (50, 800))
        self.assertEqual(plan.reasons["redundant"], "LOW_MARGINAL_VALUE")
        self.assertEqual(plan.reasons["same-cell"], "CELL_ALREADY_SELECTED")
        self.assertEqual(plan.reasons["outside"], "OUTSIDE_MISSION")

    def test_health_holds_on_clock_and_drop_counter_regression(self) -> None:
        first: dict[str, JsonValue] = {
            "seq": 1,
            "device_monotonic_ns": 1_000_000_000,
            "radar_dropped_frames": 9,
            "spool_used_bytes": 1,
            "spool_total_bytes": 10,
            "modem_connected": True,
            "charging_active": True,
            "battery_soc_pct": 80.0,
            "board_temp_c": 30.0,
            "radar_temp_c": 31.0,
            "unuploaded_chunks": 1,
        }
        second = {
            **first,
            "seq": 3,
            "device_monotonic_ns": 500_000_000,
            "radar_dropped_frames": 0,
        }
        result = analyze_health(
            [
                SessionEvent(
                    "/qvet/device_health",
                    "",
                    1_000_000_000,
                    1_000_000_000,
                    1,
                    first,
                    b"",
                ),
                SessionEvent(
                    "/qvet/device_health",
                    "",
                    2_000_000_000,
                    2_000_000_000,
                    3,
                    second,
                    b"",
                ),
            ],
            manifest_sha256="a" * 64,
            key_epoch=1,
            source="fixture",
        )
        self.assertEqual(result.advice, "HOLD")
        self.assertEqual(
            result.data["reasons"],
            [
                "GNSS_GAP",
                "RADAR_GAP",
                "HEALTH_SEQUENCE_GAP",
                "HEALTH_CLOCK_INCONSISTENT",
                "HEALTH_COUNTER_RESET",
            ],
        )

    def test_signed_capture_reports_device_health_only_to_its_tenant(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proof = prepare(root, "health-mission", 10_000_000, 2_500_000)
            settings = _settings(root)
            with (
                EnterpriseStore(root / "enterprise.sqlite3", root / "chunks") as access,
                TestClient(create_app(settings)) as client,
            ):

                def reader(tenant: str) -> dict[str, str]:
                    return _auth(
                        access.issue_api_key(
                            tenant_id=tenant,
                            role="CONTRIBUTOR",
                            scopes=("captures:read",),
                            label="health reader",
                        ).token
                    )

                path = "/api/autonomy/v1/devices/local-validator-device/health"
                response = client.get(path, headers=reader("local-validator-tenant"))
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual(result["session_id"], proof["refresh_session_id"])
                self.assertEqual(result["source"], "fixture")
                self.assertEqual(result["sample_count"], 3)
                self.assertEqual(result["advice"], "SYNC")
                self.assertEqual(result["signals"]["radar_dropped_frames_delta"], 0)
                self.assertEqual(
                    client.get(
                        path, headers=reader("local-validator-sponsor")
                    ).status_code,
                    404,
                )
                stale = access.latest_device_health(
                    "local-validator-tenant",
                    "local-validator-device",
                    now_ns=time.time_ns() + HEALTH_MAX_AGE_NS,
                )
                self.assertIsNotNone(stale)
                assert stale is not None
                self.assertEqual(
                    (stale["freshness"], stale["advice"]), ("STALE", "HOLD")
                )
                access.revoke_device_key(
                    "local-validator-tenant",
                    "local-validator-device",
                    result["key_epoch"],
                )
                revoked = client.get(
                    path, headers=reader("local-validator-tenant")
                ).json()
                self.assertEqual(
                    (revoked["key_status"], revoked["advice"]), ("REVOKED", "HOLD")
                )

                endpoint = "/api/autonomy/v1/missions/local-validator-mission/collection-advice"
                payload = {
                    "byte_budget": 1000,
                    "spend_budget_atomic": 2_500_000,
                    "candidates": [
                        {
                            "opportunity_id": "new-capture",
                            "cell": h3.latlng_to_cell(BASE_LAT_DEG, BASE_LON_DEG, 7),
                            "observed_at_ns": str(time.time_ns()),
                            "expected_quality_bps": 9000,
                            "wire_bytes": 500,
                        }
                    ],
                }
                for tenant, expected in (
                    ("local-validator-sponsor", 200),
                    ("local-validator-tenant", 404),
                ):
                    key = access.issue_api_key(
                        tenant_id=tenant,
                        role="CUSTOMER",
                        scopes=("campaigns:read",),
                        label="planner reader",
                    )
                    response = client.post(
                        endpoint, headers=_auth(key.token), json=payload
                    )
                    self.assertEqual(response.status_code, expected, response.text)
                    if expected == 200:
                        self.assertEqual(response.json()["promotion"], "shadow")
                        self.assertEqual(response.json()["estimated_atomic"], 2_250_000)
