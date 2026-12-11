from __future__ import annotations

import unittest
from typing import Literal, TypedDict

from qvet_autonomy.world.corridor_change import evaluate_change, plan_verification


class Inputs(TypedDict):
    release_id: str
    versions: tuple[int, int]
    artifacts: tuple[str, str]
    cells: list[str]
    as_of_ns: int
    max_age_ns: int
    source: Literal["fixture"]
    surveys: list[dict[str, object]]


def inputs() -> Inputs:
    return {
        "release_id": "survey",
        "versions": (1, 2),
        "artifacts": ("1" * 64, "2" * 64),
        "cells": ["8928308280fffff", "8928308280bffff"],
        "as_of_ns": 1_000,
        "max_age_ns": 100,
        "source": "fixture",
        "surveys": [],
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
    def test_repeated_displacement_and_absence_are_different(self) -> None:
        options = inputs()
        options["surveys"] = [survey(1, 100), survey(2, 105)]
        result = evaluate_change(**options)
        by_cell = {item.cell: item for item in result.events}
        self.assertEqual(by_cell["8928308280fffff"].outcome, "supported_change")
        self.assertEqual(by_cell["8928308280bffff"].outcome, "insufficient_observation")
        self.assertEqual(
            result, evaluate_change(**{**options, "surveys": options["surveys"][::-1]})
        )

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
                result = evaluate_change(**{**inputs(), "surveys": observations})
                self.assertEqual(
                    {item.outcome for item in result.events},
                    {"insufficient_observation"},
                )

    def test_correction_keeps_previous_record_and_requires_new_evidence(self) -> None:
        previous = evaluate_change(
            **{**inputs(), "surveys": [survey(1, 100), survey(2, 105)]}
        )
        options = {
            **inputs(),
            "versions": (1, 3),
            "artifacts": ("1" * 64, "3" * 64),
            "as_of_ns": 1_050,
        }
        current = evaluate_change(
            **{
                **options,
                "surveys": [
                    survey(3, 4, observed_at_ns=1_030),
                    survey(4, 5, observed_at_ns=1_035),
                ],
            },
            prior=previous,
        )
        event = next(item for item in current.events if item.cell == "8928308280fffff")
        self.assertEqual(event.outcome, "corrected_prior_result")
        self.assertEqual(event.conclusion, "observed_unchanged")
        prior_event = next(item for item in previous.events if item.cell == event.cell)
        self.assertEqual(event.supersedes, prior_event.event_id)
        self.assertEqual(prior_event.outcome, "supported_change")
        with self.assertRaises(ValueError):
            evaluate_change(
                **{**options, "artifacts": ("9" * 64, "3" * 64)}, prior=previous
            )

    def test_draft_is_blind_bounded_and_targets_only_unresolved_cells(self) -> None:
        report = evaluate_change(
            **{**inputs(), "surveys": [survey(1, 100), survey(2, 105)]}
        )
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
