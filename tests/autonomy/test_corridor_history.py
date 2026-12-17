"""Delayed synthetic uploads through the tile store, publisher and offline buyer."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import h3  # type: ignore[import-untyped]

from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.world.corridor_change import (
    ChangeEvent,
    ChangeReport,
    SurveyEvidence,
    VerificationTerms,
)
from qvet_autonomy.world.corridor_history import (
    Delivery,
    ReleasePin,
    SurveyHistory,
    Upload,
)
from qvet_autonomy.world.store import WorldGraphStore
from scripts.corridor_consumer import survey_history
from tests.autonomy.test_corridor_change import survey
from tests.autonomy.test_corridor_releases import TILE
from tests.autonomy.test_world_store import _tile

BOUNDS = (44.0, 41.0, 45.0, 42.0)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replay(root: Path, history: SurveyHistory, version: int) -> list[dict[str, object]]:
    raw = history.model_dump_json().encode()

    def fetch(number: int, suffix: str) -> bytes:
        if number > version:
            raise AssertionError("read a future release")
        name = f"v{number}.geojson" if suffix else f"v{number}-manifest.json"
        return (root / name).read_bytes()

    result = survey_history(raw, digest(raw), "route-a", version, BOUNDS, fetch)
    deliveries = result["deliveries"]
    assert isinstance(deliveries, list)
    return deliveries


def fixture(root: Path) -> SurveyHistory:
    """Freeze the decision before adding the directed response."""
    db = root / "access.db"
    with (
        EnterpriseStore(db, root / "captures") as access,
        WorldGraphStore(root / "world.db") as world,
    ):
        access.create_tenant("owner", "Owner")
        access.grant_tile("owner", TILE)

        def observe(i: int, target: int, when: int, shift_cm: int) -> None:
            tile = _tile(
                session=f"s{i}", chunk=f"c{i}", tile_id=TILE, produced_at_ns=when
            )
            point = replace(
                tile.features[0],
                feature_id=f"point-{target}",
                first_seen_ns=when,
                geometry_xyz_m=((target * 500.0 + shift_cm / 100, 0.0, 0.0),),
            )
            world.publish(replace(tile, features=(point,), observation_from_ns=when))

        def publish(v: int, at: int) -> str:
            spec = CorridorSpec(
                "route-a",
                v,
                "owner",
                "private",
                "fixture",
                "synthetic",
                ((TILE, world.latest(TILE).version),),
            )
            publish_corridor(access, world, spec, now_ns=at)
            with CorridorStore(db) as store:
                saved = store.read("owner", "route-a", v)
            assert saved is not None
            manifest, artifact, _ = saved
            (root / f"v{v}-manifest.json").write_bytes(manifest.encode())
            (root / f"v{v}.geojson").write_bytes(artifact)
            return digest(manifest.encode())

        for i in range(3):
            observe(i, i, 100 + i, 0)
        baseline = ReleasePin(version=1, manifest_sha256=publish(1, 105))
        landmarks: dict[str, str] = {}
        for point in json.loads((root / "v1.geojson").read_bytes())["features"]:
            lon, lat, _ = point["geometry"]["coordinates"]
            landmarks[h3.latlng_to_cell(lat, lon, 9)] = point["id"]
        cells = list(landmarks)
        assert len(cells) == 3

        def upload(
            i: int,
            target: int,
            when: int,
            shift: int,
            arrival: int,
            mission: str | None = None,
        ) -> Upload:
            observe(i, target, when, shift)
            evidence = SurveyEvidence.model_validate(
                survey(i, shift, cell=cells[target], observed_at_ns=when)
            )
            return Upload(
                session_id=f"s{i}",
                survey=evidence,
                received_at_ns=arrival,
                mission_id=mission,
            )

        first = (
            upload(3, 0, 110, 100, 116),
            upload(4, 0, 115, 105, 120),
            upload(5, 1, 170, 0, 175),
            upload(6, 2, 185, 0, 190),
            upload(7, 2, 195, 0, 196),
        )
        yesterday = Delivery(
            version=2, manifest_sha256=publish(2, 198), as_of_ns=200, uploads=first
        )
        late = (upload(8, 0, 190, 2, 210), upload(9, 0, 184, 4, 211))
        today = Delivery(
            version=3,
            manifest_sha256=publish(3, 215),
            as_of_ns=220,
            uploads=late,
            verification_terms=VerificationTerms(
                campaign_id="fixture",
                available_atomic=3000,
                deadline_ns=260,
                estimates={cell: (3000, 8000, 235) for cell in cells},
            ),
        )
        history = SurveyHistory(
            release_id="route-a",
            source="fixture",
            landmarks=landmarks,
            max_age_ns=100,
            baseline=baseline,
            deliveries=(yesterday, today),
        )
        frozen = replay(root, history, 3)
        drafts = frozen[-1]["draft_missions"]
        assert (
            isinstance(drafts, list)
            and len(drafts) == 1
            and drafts[0]["status"] == "DRAFT"
        )
        response = upload(10, 1, 235, 3, 240, drafts[0]["mission_id"])
        followup = Delivery(
            version=4,
            manifest_sha256=publish(4, 245),
            as_of_ns=250,
            uploads=(response,),
        )
    return history.model_copy(update={"deliveries": (*history.deliveries, followup)})


class CorridorHistoryTests(unittest.TestCase):
    def test_late_revision_and_revisit_against_same_time_control(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            history = fixture(root)
            first, second, last = history.deliveries
            delivered = replay(root, history, 4)
            self.assertEqual(delivered[:1], replay(root, history, 2))
            self.assertEqual(delivered[:2], replay(root, history, 3))
            a, b, _ = history.landmarks

            def event(index: int, cell: str) -> ChangeEvent:
                report = ChangeReport.model_validate_json(
                    json.dumps(delivered[index]["report"])
                )
                return next(e for e in report.events if e.cell == cell)

            self.assertEqual(event(0, a).conclusion, "supported_change")
            self.assertEqual(event(1, a).outcome, "corrected_prior_result")
            self.assertEqual(event(1, a).supersedes, event(0, a).event_id)
            self.assertEqual(event(1, a).conclusion, "observed_unchanged")
            revisions = delivered[1]["revisions"]
            assert isinstance(revisions, list)
            self.assertEqual([item["cell"] for item in revisions], [a])
            self.assertTrue(revisions[0]["delayed"])
            self.assertEqual(event(2, b).conclusion, "observed_unchanged")
            self.assertEqual(delivered[2]["resolved_without_revisits"], 2)
            self.assertEqual(delivered[2]["resolved"], 3)
            # Retaining both opposing pairs makes the late evidence ambiguous.
            wider = history.model_copy(update={"max_age_ns": 120})
            revised = replay(root, wider, 3)[-1]["report"]
            conflict = ChangeReport.model_validate_json(json.dumps(revised))
            changed_point = next(e for e in conflict.events if e.cell == a)
            self.assertEqual(changed_point.conclusion, "insufficient_observation")
            self.assertIsNone(changed_point.supersedes)

            def impact(step: Delivery) -> dict[str, object]:
                updated = history.model_copy(
                    update={"deliveries": (first, second, step)}
                )
                results = replay(root, updated, 4)[-1]["revisits"]
                assert isinstance(results, list)
                return dict(results[0])

            self.assertTrue(impact(last)["resolved_by_revisit"])
            row = last.uploads[0]

            def changed(item: Upload) -> Delivery:
                return last.model_copy(update={"uploads": (item,)})

            self.assertFalse(
                impact(changed(row.model_copy(update={"mission_id": None})))[
                    "resolved_by_revisit"
                ]
            )
            self.assertFalse(
                impact(last.model_copy(update={"as_of_ns": 260}))["resolved_by_revisit"]
            )
            hidden = row.model_copy(
                update={"survey": row.survey.model_copy(update={"observable": False})}
            )
            self.assertFalse(impact(changed(hidden))["resolved_by_revisit"])
            self.assertEqual(
                impact(last.model_copy(update={"uploads": (row, row)})), impact(last)
            )
            with self.assertRaisesRegex(ValueError, "conflicting survey replay"):
                impact(last.model_copy(update={"uploads": (row, hidden)}))
            for update in (
                {"received_at_ns": 234},
                {"received_at_ns": 246},
                {"session_id": "s3"},
                {"mission_id": "different"},
                {"survey": row.survey.model_copy(update={"cell": a})},
            ):
                with self.assertRaises(ValueError):
                    impact(changed(row.model_copy(update=update)))
            (root / "v3-manifest.json").write_bytes(b"{}")
            self.assertEqual(replay(root, history, 2), delivered[:1])
            with self.assertRaisesRegex(ValueError, "manifest digest"):
                replay(root, history, 4)
