from __future__ import annotations

import unittest
from dataclasses import replace

from qvet_autonomy.world.ray_change import (
    accept_fixture_visit,
    compare_visits,
    fixture_cost,
    verify_bound_report,
)
from scripts.replay_verification_mission import (
    ARTIFACTS,
    CELL,
    CONTRIBUTOR,
    RELEASE,
    TARGET_DIGEST,
    admit,
    make_draft,
    run,
    signed_fixture,
)


class RayChangeTests(unittest.TestCase):
    def test_signed_fixture_reopen_and_consumer(self) -> None:
        result = run()
        draft = result["draft"]
        shadow_proof = result["shadow_proof"]
        controls = result["analytic_change_controls"]
        assert isinstance(draft, dict)
        assert isinstance(shadow_proof, dict)
        assert isinstance(controls, list)
        self.assertEqual(draft["status"], "DRAFT")
        self.assertEqual(shadow_proof["decision"], "removal_supported")
        self.assertEqual(shadow_proof["fixture_committed_atomic"], 3_000)
        self.assertIs(shadow_proof["reward_authorized"], False)
        self.assertEqual(result["settled_atomic"], 0)
        self.assertEqual(len(controls), 7)

    def test_unfunded_stale_revoked_and_altered_evidence_fail(self) -> None:
        draft = make_draft("revisit", now=51, end=100)
        active = replace(draft, status="OPEN")
        wire, capture, registry = signed_fixture(active, 1, stamp=60, endpoint=2.0)

        def submit(
            payload: bytes, time: int, *, revoked: bool = False, approved: bool = True
        ) -> None:
            accept_fixture_visit(
                active if approved else draft,
                CELL,
                payload,
                capture,
                replace(registry, revoked=revoked),
                contributor_tenant=CONTRIBUTOR,
                independence_group="fleet",
                target_sha256=TARGET_DIGEST,
                received_ns=time,
            )

        with self.assertRaises(PermissionError):
            submit(wire, 61, approved=False)
        with self.assertRaises(PermissionError):
            submit(wire, 61, revoked=True)
        with self.assertRaises(ValueError):
            submit(wire, 100)
        with self.assertRaises(ValueError):
            submit(wire + b"\0", 61)
        with self.assertRaisesRegex(ValueError, "digest"):
            verify_bound_report(
                b"{}",
                sha256="0" * 64,
                release_id=RELEASE,
                versions=(1, 2),
                artifacts=ARTIFACTS,
                as_of_ns=90,
            )

    def test_occlusion_correlation_conflict_and_excess_cost(self) -> None:
        earlier = replace(make_draft("earlier", now=10, end=48), status="OPEN")
        latest = replace(make_draft("later", now=51, end=100), status="OPEN")
        before = [admit(earlier, 1, 20, 0.5), admit(earlier, 2, 21, 0.5)]
        crossings = [admit(latest, 3, 64, 2), admit(latest, 4, 65, 2)]
        hidden = admit(latest, 5, 66, -1)
        adverse = admit(latest, 6, 67, 0.5)
        self.assertEqual(hidden.vote.support, "occluded")
        for votes in (
            [crossings[0], hidden],
            crossings + [adverse],
            [
                crossings[0],
                replace(
                    crossings[1], independence_group=crossings[0].independence_group
                ),
            ],
        ):
            self.assertEqual(
                compare_visits(
                    before, votes, baseline_cutoff_ns=50, as_of_ns=90, max_age_ns=50
                ),
                "insufficient_observation",
            )
        self.assertEqual(fixture_cost(latest, [crossings[0], hidden], 1_000), 2_000)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            fixture_cost(latest, crossings, 2_001)
        with self.assertRaisesRegex(ValueError, "reused"):
            fixture_cost(latest, [crossings[0], crossings[0]], 1_000)
