from __future__ import annotations

import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.store import EnterpriseStore

from .test_enterprise_api import _auth, _settings


class MissionApiTests(unittest.TestCase):
    def test_only_campaign_owner_requests_bounded_mapping_work(self) -> None:
        with TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            identities: dict[str, dict[str, str]] = {}
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                for tenant in ("sponsor", "other"):
                    store.create_tenant(tenant, tenant)
                    identities[tenant] = _auth(
                        store.issue_api_key(
                            tenant_id=tenant,
                            role="CUSTOMER",
                            scopes=("campaigns:read", "campaigns:write"),
                            label=tenant,
                        ).token
                    )
            now = time.time_ns()
            expires = now + 60_000_000_000
            with TestClient(create_app(settings)) as client:
                base = "/api/autonomy/v1/campaigns"
                campaign = client.post(
                    base,
                    headers=identities["sponsor"],
                    json={
                        "campaign_id": "field-review",
                        "budget_atomic": 100_000,
                        "max_bounty_atomic": 25_000,
                        "created_at_ns": now,
                        "expires_at_ns": expires,
                    },
                )
                self.assertEqual(campaign.status_code, 201)
                url = f"{base}/field-review/missions"
                terms = {
                    "mission_id": "freshen-corridor",
                    "target_h3_cells": ["872830828ffffff"],
                    "created_at_ns": str(now),
                    "valid_from_ns": str(now),
                    "valid_until_ns": str(expires),
                    "minimum_quality_bps": 4000,
                    "budget_atomic": 70_000,
                    "max_bounty_atomic": 20_000,
                }
                self.assertEqual(
                    client.post(
                        url, headers=identities["other"], json=terms
                    ).status_code,
                    404,
                )
                for invalid in (
                    ["872830828ffffff", "872830828ffffff"],
                    ["000000000000000"],
                ):
                    self.assertEqual(
                        client.post(
                            url,
                            headers=identities["sponsor"],
                            json={**terms, "target_h3_cells": invalid},
                        ).status_code,
                        422,
                    )
                response = client.post(url, headers=identities["sponsor"], json=terms)
                self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["valid_from_ns"], str(now))
                self.assertEqual(
                    client.post(
                        url, headers=identities["sponsor"], json=terms
                    ).status_code,
                    201,
                )
                self.assertEqual(
                    client.post(
                        url,
                        headers=identities["sponsor"],
                        json={**terms, "budget_atomic": 69_000},
                    ).status_code,
                    409,
                )
                self.assertEqual(
                    client.post(
                        url,
                        headers=identities["sponsor"],
                        json={**terms, "mission_id": "overcommitted"},
                    ).status_code,
                    409,
                )
                path = "/api/autonomy/v1/missions/freshen-corridor/coverage?max_age_seconds=3600"
                self.assertEqual(
                    client.get(path, headers=identities["other"]).status_code, 404
                )
                result = client.get(path, headers=identities["sponsor"])
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(
                    result.json()["cells"],
                    [
                        {
                            "h3_cell": "872830828ffffff",
                            "state": "MISSING",
                            "observed_at_ns": None,
                            "quality_bps": None,
                        }
                    ],
                )
                self.assertEqual(result.json()["available_atomic"], 70_000)
