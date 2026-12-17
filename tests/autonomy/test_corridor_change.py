from __future__ import annotations

import unittest
from itertools import combinations
from typing import Literal, TypedDict
from unittest.mock import patch

import h3  # type: ignore[import-untyped]

from qvet_autonomy.world.corridor_change import (
    ChangeReport,
    VerificationTerms,
    compare_verification,
    evaluate_change,
    plan_verification,
)


class Inputs(TypedDict):
    release_id: str
    versions: tuple[int, int]
    artifacts: tuple[str, str]
    cells: list[str]
    as_of_ns: int
    max_age_ns: int
    source: Literal["fixture"]
    surveys: list[dict[str, object]]


def inputs(
    *surveys: dict[str, object],
    version: int = 2,
    as_of_ns: int = 1_000,
) -> Inputs:
    return {
        "release_id": "survey",
        "versions": (1, version),
        "artifacts": ("1" * 64, str(version) * 64),
        "cells": ["8928308280fffff", "8928308280bffff"],
        "as_of_ns": as_of_ns,
        "max_age_ns": 100,
        "source": "fixture",
        "surveys": list(surveys),
    }


def survey(index: int, shift: int | None, **overrides: object) -> dict[str, object]:
    return {
        "cell": "8928308280fffff",
        "digest": format(index, "064x"),
        "operator": f"operator-{index}",
        "device": f"device-{index}",
        "independence_group": f"fleet-{index}",
        "observed_at_ns": 950,
        "frame": "local_enu",
        "calibration_sha256": "a" * 64,
        "observable": True,
        "registration_error_cm": 5,
        "displacement_cm": None if shift is None else [shift, 0],
        **overrides,
    }


class CorridorChangeTests(unittest.TestCase):
    def test_shadow_selection_matches_exhaustive_spend_and_yield(self) -> None:
        data = inputs(survey(1, 100), survey(2, 105))
        resolved = data["cells"][0]
        a, b, c, d, late, zero = sorted(set(h3.grid_disk(resolved, 1)) - {resolved})
        data["cells"] = [resolved, a, b, c, d, late, zero]
        report = evaluate_change(**data)
        estimates = {
            a: (6000, 9000, 2000),
            b: (5000, 7000, 2000),
            c: (5000, 7000, 2000),
            d: (4500, 7000, 2999),
            resolved: (1, 10000, 1000),
            late: (1, 10000, 3000),
            zero: (1, 0, 1000),
        }
        subsets = [
            (sum(estimates[k][1] for k in group), -sum(estimates[k][0] for k in group))
            for size in range(5)
            for group in combinations((a, b, c, d), size)
        ]
        for budget in (0, 4499, 5000, 6000, 9500, 10000, 15500, 10**12):
            terms = VerificationTerms(
                campaign_id="buyer",
                estimates=estimates,
                available_atomic=budget,
                deadline_ns=3000,
            )
            result = compare_verification(report, terms)
            self.assertEqual(
                result,
                compare_verification(
                    report,
                    terms.model_copy(
                        update={"estimates": dict(reversed(estimates.items()))}
                    ),
                ),
            )
            self.assertEqual(result.eligible_count, 4)
            self.assertFalse(result.search.cap_hit)
            self.assertEqual(
                result.incumbent,
                plan_verification(
                    report,
                    "buyer",
                    estimates,
                    available_atomic=budget,
                    now_ns=1000,
                    deadline_ns=3000,
                ),
            )
            cells = [m.target_h3_cells[0] for m in result.candidate]
            self.assertEqual(len(cells), len(set(cells)))
            self.assertTrue(
                all(
                    m.status == "DRAFT" and m.campaign_id == "buyer"
                    for m in result.candidate
                )
            )
            best = max(row for row in subsets if -row[1] <= budget)
            self.assertEqual(
                (
                    sum(estimates[k][1] for k in cells),
                    -sum(m.budget_atomic for m in result.candidate),
                ),
                best,
            )
            self.assertEqual(result.search.upper_bound_bps, best[0])
            if budget == 10000:
                self.assertEqual(cells, [d, b])

    def test_capped_selection_keeps_best_single_and_valid_fractional_bound(
        self,
    ) -> None:
        report = evaluate_change(**inputs())
        a, b = (event.cell for event in report.events)
        terms = VerificationTerms(
            campaign_id="buyer",
            available_atomic=10**12,
            deadline_ns=3000,
            estimates={a: (1, 1, 2000), b: (10**12, 9999, 2000)},
        )
        with patch("qvet_autonomy.world.verification_selection.MAX_EXPANSIONS", 1):
            result = compare_verification(report, terms)
        self.assertTrue(result.search.cap_hit)
        self.assertEqual(result.incumbent[0].target_h3_cells, (a,))
        self.assertEqual(result.candidate[0].target_h3_cells, (b,))
        self.assertEqual(result.search.upper_bound_bps, 9999)

        # Both legacy priorities truncate to 3. Using that order for the
        # fractional relaxation would put the bound below the feasible 3 bps.
        terms = VerificationTerms(
            campaign_id="buyer",
            available_atomic=800_000_000_000,
            deadline_ns=3000,
            estimates={a: (600_000_000_000, 2, 2000), b: (800_000_000_000, 3, 2000)},
        )
        with patch("qvet_autonomy.world.verification_selection.MAX_EXPANSIONS", 1):
            result = compare_verification(report, terms)
        self.assertTrue(result.search.cap_hit)
        self.assertEqual(result.incumbent[0].target_h3_cells, (a,))
        self.assertEqual(result.candidate[0].target_h3_cells, (b,))
        self.assertEqual(result.search.upper_bound_bps, 3)

    def test_repeated_displacement_and_absence_are_different(self) -> None:
        options = inputs(survey(1, 100), survey(2, 105))
        result = evaluate_change(**options)
        by_cell = {item.cell: item for item in result.events}
        self.assertEqual(by_cell["8928308280fffff"].outcome, "supported_change")
        self.assertEqual(by_cell["8928308280bffff"].outcome, "insufficient_observation")
        options["surveys"].reverse()
        self.assertEqual(result, evaluate_change(**options))

    def test_abstains_on_missing_visibility_correlated_or_conflicting_evidence(
        self,
    ) -> None:
        for observations in (
            [survey(1, None), survey(2, None)],
            [survey(1, 100), survey(2, 110, observable=False)],
            [survey(1, 100), survey(2, 105, independence_group="fleet-1")],
            [survey(1, 100), survey(2, -100)],
            [survey(1, 100), survey(2, 100, observed_at_ns=899)],
            [survey(1, 100), survey(2, 100, calibration_sha256="b" * 64)],
            [survey(1, 100), survey(2, 100, registration_error_cm=40)],
            [survey(1, 100), survey(2, 100, frame="body")],
        ):
            with self.subTest(observations=observations):
                result = evaluate_change(**inputs(*observations))
                self.assertEqual(
                    {item.outcome for item in result.events},
                    {"insufficient_observation"},
                )

    def test_correction_keeps_previous_record_and_requires_new_evidence(self) -> None:
        previous = evaluate_change(**inputs(survey(1, 100), survey(2, 105)))
        options = inputs(
            survey(3, 4, observed_at_ns=1_030),
            survey(4, 5, observed_at_ns=1_035),
            version=3,
            as_of_ns=1_050,
        )
        current = evaluate_change(**options, prior=previous)
        event = next(item for item in current.events if item.cell == "8928308280fffff")
        self.assertEqual(event.outcome, "corrected_prior_result")
        self.assertEqual(event.conclusion, "observed_unchanged")
        prior_event = next(item for item in previous.events if item.cell == event.cell)
        self.assertEqual(event.supersedes, prior_event.event_id)
        self.assertEqual(prior_event.outcome, "supported_change")
        options["artifacts"] = ("9" * 64, "3" * 64)
        with self.assertRaises(ValueError):
            evaluate_change(**options, prior=previous)

    def test_draft_is_blind_bounded_and_targets_only_unresolved_cells(self) -> None:
        report = evaluate_change(**inputs(survey(1, 100), survey(2, 105)))
        missions = plan_verification(
            report,
            "funded-campaign",
            {"8928308280bffff": (3_000, 6000, 2_000)},
            available_atomic=3_000,
            now_ns=1_000,
            deadline_ns=3_000,
        )
        self.assertEqual(len(missions), 1)
        payload = missions[0].to_dict()
        self.assertEqual(payload["target_h3_cells"], ["8928308280bffff"])
        self.assertEqual(payload["max_bounty_atomic"], 3_000)
        self.assertEqual(payload["status"], "DRAFT")
        self.assertNotIn("expected_change", payload)

    def test_revisit_with_stale_and_occluded_evidence_does_not_replace_prior(
        self,
    ) -> None:
        cell = "8928308280fffff"
        prior = evaluate_change(**inputs(survey(1, 100), survey(2, 105)))
        published = prior.model_dump_json()
        later = evaluate_change(
            **inputs(
                survey(3, 1, observed_at_ns=1_299),
                survey(4, 2, observed_at_ns=1_360, observable=False),
                survey(5, 3, observed_at_ns=1_370, frame="body"),
                version=3,
                as_of_ns=1_400,
            ),
            prior=prior,
        )
        delivered = ChangeReport.model_validate_json(later.model_dump_json())
        unresolved = next(item for item in delivered.events if item.cell == cell)
        self.assertEqual(delivered.versions, (1, 3))
        self.assertEqual(unresolved.outcome, "insufficient_observation")
        self.assertIsNone(unresolved.supersedes)
        self.assertEqual(prior.model_dump_json(), published)
        self.assertEqual(
            next(item for item in prior.events if item.cell == cell).outcome,
            "supported_change",
        )
        drafts = plan_verification(
            delivered,
            "funded-campaign",
            {cell: (3_000, 8_000, 1_600)},
            available_atomic=3_000,
            now_ns=1_500,
            deadline_ns=2_000,
        )
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].status, "DRAFT")
        self.assertEqual(drafts[0].budget_atomic, 3_000)
        self.assertNotIn("expected_change", drafts[0].to_dict())
