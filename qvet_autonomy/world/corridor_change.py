"""Advisory, evidence-bound change decisions for pinned corridor releases."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal

import h3  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field

from qvet_autonomy.contracts._base import deterministic_id, serialize_value
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.world.verification_selection import (
    Choice,
    Selection,
    bounded_selection,
    by_ratio,
)

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, Field(min_length=1, max_length=128)]
Nanoseconds = Annotated[int, Field(ge=0, lt=2**63)]
Centimeters = Annotated[int, Field(ge=-20_000, le=20_000)]
Conclusion = Literal[
    "observed_unchanged", "supported_change", "insufficient_observation"
]
Outcome = Literal[
    "observed_unchanged",
    "supported_change",
    "insufficient_observation",
    "corrected_prior_result",
]
EvidenceSource = Literal["fixture", "research"]
ALGORITHM: Literal["qvet.corridor_change/1"] = "qvet.corridor_change/1"


class ChangeContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SurveyEvidence(ChangeContract):
    cell: str
    digest: Digest
    operator: Identifier
    device: Identifier
    independence_group: Identifier
    observed_at_ns: Nanoseconds
    frame: Identifier
    calibration_sha256: Digest
    observable: bool
    registration_error_cm: Annotated[int, Field(ge=0, le=20_000)]
    displacement_cm: (
        Annotated[list[Centimeters], Field(min_length=2, max_length=2)] | None
    )


class SurveyPacket(ChangeContract):
    release_id: Identifier
    versions: tuple[int, int]
    artifacts: tuple[Digest, Digest]
    source: EvidenceSource
    cells: Annotated[list[str], Field(min_length=1, max_length=256)]
    surveys: Annotated[list[SurveyEvidence], Field(max_length=2048)]


class ChangeEvent(ChangeContract):
    event_id: str
    cell: str
    outcome: Outcome
    conclusion: Conclusion
    evidence: tuple[Digest, ...]
    reason: str
    supersedes: str | None


class ChangeReport(ChangeContract):
    algorithm: Literal["qvet.corridor_change/1"] = ALGORITHM
    release_id: Identifier
    versions: tuple[int, int]
    artifacts: tuple[Digest, Digest]
    as_of_ns: Nanoseconds
    max_age_ns: Nanoseconds
    source: EvidenceSource
    events: tuple[ChangeEvent, ...]


class VerificationTerms(ChangeContract):
    campaign_id: Identifier
    available_atomic: Annotated[int, Field(ge=0, le=10**12)]
    deadline_ns: Nanoseconds
    estimates: Annotated[dict[str, tuple[int, int, int]], Field(max_length=256)]


def _norm_sq(vector: Sequence[int]) -> int:
    return sum(i * i for i in vector)


def _conclusion(
    observations: Sequence[SurveyEvidence], *, as_of_ns: int, max_age_ns: int
) -> tuple[Conclusion, str, tuple[str, ...]]:
    usable = [
        (row, row.displacement_cm)
        for row in observations
        if row.observable
        and row.displacement_cm is not None
        and row.frame == "local_enu"
        and 0 <= as_of_ns - row.observed_at_ns <= max_age_ns
        and row.registration_error_cm <= 20
    ]
    if len(usable) < 2:
        return "insufficient_observation", "missing_fresh_visible_geometry", ()
    evidence = tuple(sorted(row.digest for row, _ in usable))
    if len({row.calibration_sha256 for row, _ in usable}) != 1:
        return "insufficient_observation", "incompatible_calibration_evidence", evidence
    independent = any(
        a.operator != b.operator
        and a.device != b.device
        and a.independence_group != b.independence_group
        for i, (a, _) in enumerate(usable)
        for b, _ in usable[i + 1 :]
    )
    if not independent:
        return "insufficient_observation", "correlated_observations", evidence
    # Include registration error on the conservative side of both thresholds.
    if all(
        _norm_sq(vector) <= (30 - row.registration_error_cm) ** 2
        for row, vector in usable
    ):
        return (
            "observed_unchanged",
            "matched_geometry_inside_stability_margin",
            evidence,
        )
    if all(
        _norm_sq(vector) >= (75 + row.registration_error_cm) ** 2
        for row, vector in usable
    ) and all(
        _norm_sq((v[0] - w[0], v[1] - w[1]))
        <= (50 - a.registration_error_cm - b.registration_error_cm) ** 2
        for i, (a, v) in enumerate(usable)
        for b, w in usable[i + 1 :]
    ):
        return "supported_change", "corroborated_positive_displacement", evidence
    return "insufficient_observation", "ambiguous_or_conflicting_geometry", evidence


def evaluate_change(
    *,
    release_id: str,
    versions: tuple[int, int],
    artifacts: tuple[str, str],
    cells: Sequence[str],
    as_of_ns: int,
    max_age_ns: int,
    source: EvidenceSource,
    surveys: Sequence[Mapping[str, object] | SurveyEvidence],
    prior: ChangeReport | None = None,
) -> ChangeReport:
    """Standalone packets contain only new observations after a prior decision."""
    return _evaluate_window(
        release_id=release_id,
        versions=versions,
        artifacts=artifacts,
        cells=cells,
        as_of_ns=as_of_ns,
        max_age_ns=max_age_ns,
        source=source,
        surveys=surveys,
        prior=prior,
        cumulative=False,
    )


def _evaluate_window(
    *,
    release_id: str,
    versions: tuple[int, int],
    artifacts: tuple[str, str],
    cells: Sequence[str],
    as_of_ns: int,
    max_age_ns: int,
    source: EvidenceSource,
    surveys: Sequence[Mapping[str, object] | SurveyEvidence],
    prior: ChangeReport | None,
    cumulative: bool,
) -> ChangeReport:
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", release_id)
        or len(versions) != 2
        or any(type(v) is not int for v in versions)
        or not 0 < versions[0] < versions[1] < 2**31
        or len(artifacts) != 2
        or any(not re.fullmatch(r"[0-9a-f]{64}", x) for x in artifacts)
        or not 1 <= len(cells) <= 256
        or len(cells) != len(set(cells))
        or any(not h3.is_valid_cell(cell) for cell in cells)
        or len({h3.get_resolution(cell) for cell in cells}) != 1
        or type(max_age_ns) is not int
        or not 0 < max_age_ns < 2**63
        or type(as_of_ns) is not int
        or not 0 < as_of_ns < 2**63
        or source not in ("fixture", "research")
        or len(surveys) > 2048
    ):
        raise ValueError("invalid corridor comparison bounds")
    previous: dict[str, ChangeEvent] = {}
    if prior is not None:
        if (
            prior.release_id != release_id
            or prior.versions[0] != versions[0]
            or not versions[0] < prior.versions[1] < versions[1]
            or prior.artifacts[0] != artifacts[0]
            or prior.source != source
            or prior.as_of_ns >= as_of_ns
            or len(prior.events) != len({event.cell for event in prior.events})
        ):
            raise ValueError("previous decision does not pin an earlier comparison")
        previous = {event.cell: event for event in prior.events}

    grouped: dict[str, list[SurveyEvidence]] = {cell: [] for cell in cells}
    seen: set[str] = set()
    prior_digests = {digest for event in previous.values() for digest in event.evidence}
    for raw in surveys:
        row = (
            raw
            if isinstance(raw, SurveyEvidence)
            else SurveyEvidence.model_validate(raw)
        )
        if (
            row.cell not in grouped
            or row.digest in seen
            or (not cumulative and row.digest in prior_digests)
        ):
            raise ValueError("survey must be unique, new and within the selected cells")
        if (
            not cumulative
            and prior is not None
            and row.observed_at_ns <= prior.as_of_ns
        ):
            raise ValueError(
                "corrections require observations after the previous decision"
            )
        seen.add(row.digest)
        grouped[row.cell].append(row)

    events: list[ChangeEvent] = []
    for cell, observations in sorted(grouped.items()):
        conclusion, reason, evidence = _conclusion(
            observations, as_of_ns=as_of_ns, max_age_ns=max_age_ns
        )
        old = previous.get(cell)
        supersedes = None
        outcome: Outcome = conclusion
        if (
            old is not None
            and old.conclusion not in (conclusion, "insufficient_observation")
            and conclusion != "insufficient_observation"
        ):
            supersedes = old.event_id
            outcome = "corrected_prior_result"
        raw_event = {
            "cell": cell,
            "outcome": outcome,
            "conclusion": conclusion,
            "reason": reason,
            "evidence": evidence,
            "supersedes": supersedes,
        }
        event_id = deterministic_id(
            ALGORITHM,
            serialize_value(
                (
                    release_id,
                    versions,
                    artifacts,
                    source,
                    as_of_ns,
                    max_age_ns,
                    raw_event,
                )
            ),
        )
        events.append(
            ChangeEvent(
                event_id=event_id,
                cell=cell,
                outcome=outcome,
                conclusion=conclusion,
                reason=reason,
                evidence=evidence,
                supersedes=supersedes,
            )
        )
    return ChangeReport(
        release_id=release_id,
        versions=versions,
        artifacts=artifacts,
        as_of_ns=as_of_ns,
        max_age_ns=max_age_ns,
        source=source,
        events=tuple(events),
    )


def plan_verification(
    report: ChangeReport,
    campaign_id: str,
    estimates: Mapping[str, tuple[int, int, int]],
    *,
    available_atomic: int,
    now_ns: int,
    deadline_ns: int,
) -> tuple[MappingMissionV1, ...]:
    """Rank unresolved cells by assumed resolution probability per atomic unit.

    Estimate tuple: atomic collection cost, probability in basis points, ready timestamp.
    Returns unregistered DRAFT terms. The existing funding and eligibility gates still apply.
    """
    eligible = _eligible(report, estimates, available_atomic, now_ns, deadline_ns)
    return _drafts(
        report, campaign_id, by_ratio(eligible, available_atomic), now_ns, deadline_ns
    )


@dataclass(frozen=True, slots=True)
class VerificationComparison:
    incumbent: tuple[MappingMissionV1, ...]
    candidate: tuple[MappingMissionV1, ...]
    eligible_count: int
    search: Selection


def compare_verification(
    report: ChangeReport, terms: VerificationTerms
) -> VerificationComparison:
    """Compare two draft sets at the same report time, with no funding effects."""
    now = report.as_of_ns
    eligible = _eligible(
        report, terms.estimates, terms.available_atomic, now, terms.deadline_ns
    )
    incumbent = by_ratio(eligible, terms.available_atomic)
    search = bounded_selection(eligible, terms.available_atomic, incumbent)
    return VerificationComparison(
        _drafts(report, terms.campaign_id, incumbent, now, terms.deadline_ns),
        _drafts(report, terms.campaign_id, search.cells, now, terms.deadline_ns),
        len(eligible),
        search,
    )


def _eligible(
    report: ChangeReport,
    estimates: Mapping[str, tuple[int, int, int]],
    available_atomic: int,
    now_ns: int,
    deadline_ns: int,
) -> tuple[Choice, ...]:
    if (
        any(type(value) is not int for value in (available_atomic, now_ns, deadline_ns))
        or not 0 <= available_atomic <= 10**12
        or not report.as_of_ns <= now_ns < deadline_ns < 2**63
    ):
        raise ValueError("invalid verification budget or deadline")
    by_cell = {event.cell: event for event in report.events}
    choices: list[Choice] = []
    for cell, (cost, resolution_bps, ready_ns) in estimates.items():
        if (
            cell not in by_cell
            or any(type(v) is not int for v in (cost, resolution_bps, ready_ns))
            or not 0 < cost <= 10**12
            or not 0 <= resolution_bps <= 10_000
            or ready_ns < now_ns
        ):
            raise ValueError("invalid bounded verification estimate")
        if (
            by_cell[cell].conclusion == "insufficient_observation"
            and ready_ns < deadline_ns
            and resolution_bps
        ):
            choices.append(Choice(cell, cost, resolution_bps))
    # Preserve the original integer priority and tie order for existing consumers.
    return tuple(
        sorted(
            choices,
            key=lambda c: (-(c.resolution_bps * 10**12 // c.cost), c.cost, c.cell),
        )
    )


def _drafts(
    report: ChangeReport,
    campaign_id: str,
    selected: tuple[Choice, ...],
    now_ns: int,
    deadline_ns: int,
) -> tuple[MappingMissionV1, ...]:
    by_cell = {event.cell: event for event in report.events}
    drafts: list[MappingMissionV1] = []
    for item in selected:
        cell, cost = item.cell, item.cost
        drafts.append(
            MappingMissionV1(
                mission_id=deterministic_id(
                    "qvet.blind_resurvey/1", [campaign_id, by_cell[cell].event_id]
                ),
                campaign_id=campaign_id,
                target_h3_cells=(cell,),
                valid_from_ns=now_ns,
                valid_until_ns=deadline_ns,
                minimum_quality=0.8,
                currency="USDC",
                budget_atomic=cost,
                max_bounty_atomic=cost,
                status="DRAFT",
                created_at_ns=now_ns,
            )
        )
    return tuple(drafts)
