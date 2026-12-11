import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

import h3  # type: ignore[import-untyped]
from fastapi.testclient import TestClient

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.world.ray_change import RayChangeReport
from qvet_autonomy.world.store import WorldGraphStore
from scripts.corridor_consumer import (
    PinnedRelease,
    compare_releases,
    count_landmarks,
    inspect_landmarks,
    main,
)
from tests.autonomy.test_enterprise_api import _auth, _settings
from tests.autonomy.test_world_store import _tile

TILE = f"tile:enu:41.715100:44.827100:{'a' * 64}"


class CorridorReleaseTests(unittest.TestCase):
    def test_buyer_cli_starts_without_server_dependencies(self) -> None:
        result = subprocess.run(
            [sys.executable, "-S", "-m", "scripts.corridor_consumer", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--compare-version", result.stdout)

    def test_private_release_pins_bytes_across_reopen_and_new_tile_version(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                WorldGraphStore(settings.worldgraph_database_path) as world,
            ):
                for tenant in ("owner", "other"):
                    access.create_tenant(tenant, tenant)
                owner = access.issue_api_key(
                    tenant_id="owner",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="owner",
                )
                other = access.issue_api_key(
                    tenant_id="other",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="other",
                )
                world.publish(_tile(session="s1", chunk="c1", tile_id=TILE))
                access.grant_tile("owner", TILE)
                spec = CorridorSpec(
                    "route-a",
                    1,
                    "owner",
                    "private",
                    "fixture",
                    "fixture-local",
                    ((TILE, 1),),
                )
                manifest = publish_corridor(access, world, spec, now_ns=500)
                self.assertEqual(
                    publish_corridor(access, world, spec, now_ns=600), manifest
                )
                world.publish(
                    _tile(session="s2", chunk="c2", tile_id=TILE, produced_at_ns=700)
                )
                with self.assertRaises(ValueError):
                    publish_corridor(
                        access,
                        world,
                        CorridorSpec(
                            "route-a",
                            1,
                            "owner",
                            "private",
                            "fixture",
                            "fixture-local",
                            ((TILE, 2),),
                        ),
                        now_ns=800,
                    )
                publish_corridor(
                    access,
                    world,
                    CorridorSpec(
                        "route-a",
                        2,
                        "owner",
                        "private",
                        "fixture",
                        "fixture-local",
                        ((TILE, 2),),
                    ),
                    now_ns=800,
                )
            with TestClient(create_app(settings)) as client:
                path = "/api/autonomy/v1/corridors/route-a/1"
                self.assertEqual(
                    client.get(path, headers=_auth(other.token)).status_code, 404
                )
                metadata = client.get(path, headers=_auth(owner.token))
                artifact = client.get(f"{path}/artifact", headers=_auth(owner.token))
                self.assertEqual(metadata.json(), manifest)
                self.assertEqual(artifact.status_code, 200)
                self.assertEqual(
                    hashlib.sha256(artifact.content).hexdigest(),
                    manifest["artifact_sha256"],
                )
                self.assertEqual(manifest["tiles"][0]["version"], 1)
                self.assertEqual(
                    artifact.json()["features"][0]["properties"]["tile_version"], 1
                )
                self.assertGreater(
                    count_landmarks(
                        metadata.json(),
                        artifact.content,
                        "route-a",
                        1,
                        (44, 41, 45, 42),
                    ),
                    0,
                )
                summary = inspect_landmarks(
                    metadata.json(),
                    artifact.content,
                    "route-a",
                    1,
                    (44, 41, 45, 42),
                    as_of_ns=1_000_000_200,
                    max_age_ns=1_000_000_000,
                    minimum_confidence_bps=7500,
                )
                self.assertEqual(summary.fresh, 1)
                self.assertEqual(summary.stale, 0)
                self.assertEqual(summary.oldest_seen_ns, 200)
                stale = inspect_landmarks(
                    metadata.json(),
                    artifact.content,
                    "route-a",
                    1,
                    (44, 41, 45, 42),
                    as_of_ns=1_000_000_201,
                    max_age_ns=1_000_000_000,
                    minimum_confidence_bps=7500,
                )
                self.assertEqual(stale.stale, 1)
                second_path = "/api/autonomy/v1/corridors/route-a/2"
                second_manifest = (
                    client.get(second_path, headers=_auth(owner.token))
                    .raise_for_status()
                    .json()
                )
                second_bytes = (
                    client.get(second_path + "/artifact", headers=_auth(owner.token))
                    .raise_for_status()
                    .content
                )
                comparison = compare_releases(
                    "route-a",
                    PinnedRelease(1, metadata.json(), artifact.content),
                    PinnedRelease(2, second_manifest, second_bytes),
                    (44, 41, 45, 42),
                    as_of_ns=1_000_000_201,
                    max_age_ns=1_000_000_000,
                )
                self.assertEqual(
                    (comparison.fresh_delta, comparison.stale_delta), (1, -1)
                )
                cell = h3.latlng_to_cell(41.7151, 44.8271, 9)
                packet = Path(directory) / "survey.json"
                packet.write_text(
                    json.dumps(
                        {
                            "release_id": "route-a",
                            "versions": [1, 2],
                            "artifacts": [
                                hashlib.sha256(artifact.content).hexdigest(),
                                hashlib.sha256(second_bytes).hexdigest(),
                            ],
                            "cells": [cell],
                            "source": "fixture",
                            "surveys": [],
                        }
                    ),
                    encoding="utf-8",
                )
                shadow = (
                    RayChangeReport(
                        source="fixture",
                        release_id="route-a",
                        versions=(1, 2),
                        artifacts=(
                            hashlib.sha256(artifact.content).hexdigest(),
                            hashlib.sha256(second_bytes).hexdigest(),
                        ),
                        cell=cell,
                        as_of_ns=1_000_000_201,
                        decision="insufficient_observation",
                        before=(),
                        after=(),
                    )
                    .model_dump_json()
                    .encode()
                )
                shadow_path = Path(directory) / "ray-proof.json"
                shadow_path.write_bytes(shadow)

                class LocalTransport:
                    def open(self, request: Request, *, timeout: int) -> io.BytesIO:
                        response = client.get(
                            request.selector, headers=dict(request.header_items())
                        )
                        return io.BytesIO(response.raise_for_status().content)

                output = io.StringIO()
                with (
                    patch(
                        "scripts.corridor_consumer.build_opener",
                        return_value=LocalTransport(),
                    ),
                    patch.dict("os.environ", {"QVET_CORRIDOR_API_TOKEN": owner.token}),
                    patch("sys.stdout", output),
                    patch.object(
                        sys,
                        "argv",
                        [
                            "corridor_consumer",
                            "http://127.0.0.1",
                            "route-a",
                            "2",
                            "44",
                            "41",
                            "45",
                            "42",
                            "--compare-version",
                            "1",
                            "--as-of-ns",
                            "1000000201",
                            "--max-age-seconds",
                            "1",
                            "--survey-packet",
                            str(packet),
                        ],
                    ),
                ):
                    main()
                    with patch.object(
                        sys,
                        "argv",
                        [
                            *sys.argv,
                            "--ray-proof",
                            str(shadow_path),
                            "--ray-proof-sha256",
                            hashlib.sha256(shadow).hexdigest(),
                        ],
                    ):
                        main()
                change, attached = map(json.loads, output.getvalue().splitlines())
                self.assertEqual(change["versions"], [1, 2])
                self.assertEqual(
                    change["events"][0]["outcome"], "insufficient_observation"
                )
                self.assertEqual(attached["report"], change)
                self.assertEqual(
                    attached["shadow_ray_evidence"]["decision"],
                    "insufficient_observation",
                )
                self.assertIs(
                    attached["shadow_ray_evidence"]["reward_authorized"], False
                )
                with self.assertRaisesRegex(ValueError, "does not match"):
                    compare_releases(
                        "route-a",
                        PinnedRelease(1, metadata.json(), artifact.content),
                        PinnedRelease(2, second_manifest, second_bytes + b" "),
                        (44, 41, 45, 42),
                        as_of_ns=1_000_000_201,
                        max_age_ns=1_000_000_000,
                    )
                with self.assertRaisesRegex(ValueError, "does not match"):
                    count_landmarks(
                        metadata.json(),
                        artifact.content + b" ",
                        "route-a",
                        1,
                        (44, 41, 45, 42),
                    )
                with (
                    CorridorStore(settings.enterprise_database_path) as store,
                    store.connection,
                ):
                    store.connection.execute(
                        "UPDATE corridor_releases SET artifact = ? WHERE release_id = ? AND version = ?",
                        (b"tampered", "route-a", 1),
                    )
                unavailable = client.get(f"{path}/artifact", headers=_auth(owner.token))
                self.assertEqual(unavailable.status_code, 503)
                self.assertEqual(
                    unavailable.json()["error"]["code"], "ARTIFACT_UNAVAILABLE"
                )
                self.assertEqual(
                    client.get(path, headers=_auth(other.token)).status_code, 404
                )

    def test_research_and_unentitled_sources_fail_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                WorldGraphStore(settings.worldgraph_database_path) as world,
            ):
                access.create_tenant("owner", "owner")
                world.publish(_tile(session="s1", chunk="c1", tile_id=TILE))
                with self.assertRaises(ValueError):
                    publish_corridor(
                        access,
                        world,
                        CorridorSpec(
                            "route-a",
                            1,
                            "owner",
                            "private",
                            "fixture",
                            "fixture",
                            ((TILE, 1),),
                        ),
                        now_ns=500,
                    )
                access.grant_tile("owner", TILE)
                with self.assertRaises(ValueError):
                    publish_corridor(
                        access,
                        world,
                        CorridorSpec(
                            "route-a",
                            1,
                            "owner",
                            "commercial",
                            "research",
                            "terms",
                            ((TILE, 1),),
                        ),
                        now_ns=500,
                    )
