"""Replay a buyer's pinned corridor deliveries in order of knowledge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from qvet_autonomy.contracts._base import deterministic_id, serialize_value
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.world.corridor_change import (
    ChangeContract,
    ChangeReport,
    Digest,
    EvidenceSource,
    Identifier,
    Nanoseconds,
    SurveyEvidence,
    VerificationTerms,
    _evaluate_window,
    plan_verification,
)


class Upload(ChangeContract):
    session_id: Identifier
    received_at_ns: Nanoseconds
    survey: SurveyEvidence
    mission_id: Identifier | None = None


class ReleasePin(ChangeContract):
    version: Annotated[int, Field(gt=0, lt=2**31)]
    manifest_sha256: Digest


class Delivery(ReleasePin):
    as_of_ns: Nanoseconds
    uploads: Annotated[tuple[Upload, ...], Field(max_length=2048)]
    verification_terms: VerificationTerms | None = None


class SurveyHistory(ChangeContract):
    release_id: Identifier
    source: EvidenceSource
    baseline: ReleasePin
    # One baseline point ID per requested H3 cell. Association is supplied
    # by the survey, never inferred from proximity or the newest point ID.
    landmarks: Annotated[dict[str, str], Field(min_length=1, max_length=256)]
    max_age_ns: Nanoseconds
    deliveries: Annotated[tuple[Delivery, ...], Field(min_length=1, max_length=32)]


@dataclass(frozen=True)
class ReleaseFacts:
    artifact_sha256: str
    published_at_ns: int
    observation_from_ns: int
    observation_to_ns: int
    sessions: dict[str, frozenset[str]]
    target_tiles: dict[str, str]


def replay_history(
    history: SurveyHistory,
    through_version: int,
    load: Callable[[ReleasePin], ReleaseFacts],
) -> list[dict[str, object]]:
    """Use release availability for inclusion and observation time for expiry."""
    baseline = load(history.baseline)
    last_version = history.baseline.version
    last_publication = baseline.published_at_ns
    previous: ChangeReport | None = None
    known: dict[str, Upload] = {}
    sources: set[tuple[str, str]] = set()
    missions: dict[str, MappingMissionV1] = {}
    sessions = baseline.sessions
    results: list[dict[str, object]] = []
    planned = False
    # Bind only the common request and the prefix available at each decision.
    # A report alone omits observations that have yet to find a second witness.
    checkpoint = deterministic_id(
        "qvet.corridor_history/1",
        history.model_dump(mode="json", exclude={"deliveries"}),
        length=64,
    )

    def snapshot(
        step: Delivery,
        release: ReleaseFacts,
        prior: ChangeReport | None,
        *,
        include_directed: bool,
    ) -> ChangeReport:
        return _evaluate_window(
            cumulative=True,
            prior=prior,
            release_id=history.release_id,
            versions=(history.baseline.version, step.version),
            artifacts=(baseline.artifact_sha256, release.artifact_sha256),
            source=history.source,
            cells=tuple(history.landmarks),
            as_of_ns=step.as_of_ns,
            max_age_ns=history.max_age_ns,
            surveys=[
                item.survey
                for item in known.values()
                if include_directed or item.mission_id is None
            ],
        )

    for step in history.deliveries:
        if not last_version < step.version <= through_version:
            raise ValueError(
                "expected increasing deliveries through the selected release"
            )
        release = load(step)
        if not last_publication <= release.published_at_ns <= step.as_of_ns or (
            previous is not None and step.as_of_ns <= previous.as_of_ns
        ):
            raise ValueError("release was unavailable at the declared decision time")
        for tile in set(baseline.target_tiles.values()):
            if tile not in release.sessions or not sessions[tile].issubset(
                release.sessions[tile]
            ):
                raise ValueError("delivery dropped prior target lineage")

        delayed: set[str] = set()
        added: set[str] = set()
        for item in step.uploads:
            row = item.survey
            if row.digest in known:
                if known[row.digest] != item:
                    raise ValueError("conflicting survey replay")
                continue
            tile_id = baseline.target_tiles.get(row.cell)
            if (
                tile_id is None
                or item.session_id not in release.sessions[tile_id]
                or item.session_id in sessions[tile_id]
                or (item.session_id, row.cell) in sources
                or not release.observation_from_ns
                <= row.observed_at_ns
                <= release.observation_to_ns
                or not row.observed_at_ns
                <= item.received_at_ns
                <= release.published_at_ns
            ):
                raise ValueError("upload does not match new release lineage or timing")
            if item.mission_id is not None:
                draft = missions.get(item.mission_id)
                if (
                    draft is None
                    or draft.target_h3_cells != (row.cell,)
                    or not draft.valid_from_ns
                    < row.observed_at_ns
                    < draft.valid_until_ns
                ):
                    raise ValueError(
                        "revisit does not match a prior draft, cell or window"
                    )
            if previous is not None and row.observed_at_ns <= previous.as_of_ns:
                delayed.add(row.cell)
            known[row.digest] = item
            sources.add((item.session_id, row.cell))
            added.add(row.cell)

        report = snapshot(step, release, previous, include_directed=True)
        prior = {e.cell: e for e in previous.events} if previous else {}
        revisions: list[dict[str, object]] = []
        for event in report.events:
            old = prior.get(event.cell)
            if old is None or (
                event.cell not in added
                and (old.conclusion, old.reason, old.evidence)
                == (event.conclusion, event.reason, event.evidence)
            ):
                continue
            revisions.append(
                {
                    "cell": event.cell,
                    "landmark": history.landmarks[event.cell],
                    "previous_event_id": old.event_id,
                    "event_id": event.event_id,
                    "before": old.conclusion,
                    "after": event.conclusion,
                    "delayed": event.cell in delayed,
                    "new_evidence": event.cell in added,
                }
            )
        result: dict[str, object] = {
            "report": report.model_dump(mode="json"),
            "requested": len(report.events),
            "resolved": sum(
                e.conclusion != "insufficient_observation" for e in report.events
            ),
            "manifest_sha256": step.manifest_sha256,
            "published_at_ns": str(release.published_at_ns),
            "revisions": revisions,
        }
        if missions:
            # Age both alternatives to the same buyer clock and retain all
            # background arrivals, including delayed evidence for a draft cell.
            control = snapshot(step, release, None, include_directed=False)
            before = {e.cell: e for e in control.events}
            after = {e.cell: e for e in report.events}
            responses = {item.mission_id for item in known.values() if item.mission_id}
            result["resolved_without_revisits"] = sum(
                e.conclusion != "insufficient_observation" for e in control.events
            )
            revisits: list[dict[str, object]] = []
            for key, draft in missions.items():
                cell = draft.target_h3_cells[0]
                background, actual = before[cell], after[cell]
                delta = int(actual.conclusion != "insufficient_observation") - int(
                    background.conclusion != "insufficient_observation"
                )
                within_deadline = step.as_of_ns < draft.valid_until_ns
                revisits.append(
                    {
                        "mission_id": key,
                        "cell": cell,
                        "response_available": key in responses,
                        "without_revisit": background.conclusion,
                        "without_revisit_reason": background.reason,
                        "with_revisit": actual.conclusion,
                        "with_revisit_reason": actual.reason,
                        "resolution_delta": delta,
                        "within_deadline": within_deadline,
                        "resolved_by_revisit": (
                            key in responses and within_deadline and delta == 1
                        ),
                    }
                )
            result["revisits"] = revisits
        terms = step.verification_terms
        if terms is not None:
            if planned:
                raise ValueError("one frozen selection per revisit comparison")
            planned = True
            drafts = plan_verification(
                report,
                terms.campaign_id,
                terms.estimates,
                available_atomic=terms.available_atomic,
                now_ns=step.as_of_ns,
                deadline_ns=terms.deadline_ns,
            )
            missions = {m.mission_id: m for m in drafts}
            result["draft_missions"] = [m.to_dict() for m in drafts]
        checkpoint = deterministic_id(
            "qvet.corridor_delivery/1",
            [checkpoint, step.model_dump(mode="json"), serialize_value(result)],
            length=64,
        )
        result["checkpoint_sha256"] = checkpoint
        results.append(result)
        if step.version == through_version:
            return results
        previous = report
        last_version, last_publication, sessions = (
            step.version,
            release.published_at_ns,
            release.sessions,
        )
    raise ValueError("selected release is missing from the survey history")
