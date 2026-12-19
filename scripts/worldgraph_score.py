"""Sealed scheduled slots, matched controls and a separate geometry scorer."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from random import Random

from qvet_autonomy.contracts._base import deterministic_id
from qvet_autonomy.world.corridor_change import SurveyEvidence, evaluate_change
from qvet_autonomy.world.landmark_revision import (
    AGE,
    ERROR,
    NS,
    UNKNOWN,
    Answer,
    Method,
    RevisionIndex,
    Visit,
    rebuild,
)
from qvet_autonomy.world.revisit_slot import BUDGET, Offer, choices, draft
from scripts.worldgraph_capture import digest, encode, intake, profile, write_once
from scripts.worldgraph_delivery import resolved
from scripts.worldgraph_scene import MOVED, PINS, SCREEN, START, Point, generate

FAMILIES = ("clear", "redundant", "conflict", "screened", "midpoint")
SEEDS = (17, 43)
METHODS: tuple[Method, ...] = ("snapshot", "nearest", "unique")
CLOCKS = tuple(START + i * NS for i in (70, 82, 96))
TRUTH = (
    "supported_change",
    "observed_unchanged",
    "supported_change",
    "observed_unchanged",
)


def initial() -> tuple[tuple[int, int, tuple[Point, ...]], ...]:
    return (
        (0, 0, PINS),
        (1, 20, (PINS[3],)),
        (2, 24, (PINS[3],)),
        (3, 46, (MOVED[2],)),
        (4, 50, (MOVED[0],)),
        (5, 54, (MOVED[1],)),
        (6, 48, (MOVED[0],)),
    )


def observe(
    root: Path,
    session: str,
    rig: str,
    t: int,
    received: int,
    points: tuple[Point, ...],
    seed: int,
) -> Visit:
    path = root / f"{session}.mcap"
    generate(path, rig, t, points, seed)
    v, _ = intake(root, path, profile(rig), START + received * NS)
    if v is None:
        raise ValueError("expected simulated observation")
    return v


def snapshot_check(
    base: Visit, available: tuple[Visit, ...], now: int, answers: dict[str, Answer]
) -> None:
    # One original buyer request per pin, even for co-resident landmarks.
    for e in base.echoes:
        cell = base.cell(e)
        expected = answers[e.feature]
        rows = [
            SurveyEvidence(
                cell=cell,
                digest=l.acquisition,
                operator=l.rig,
                device=l.rig,
                independence_group=l.rig,
                observed_at_ns=l.at_ns,
                frame="local_enu",
                calibration_sha256=deterministic_id(
                    "qvet.fixture_enu/1", ERROR, length=64
                ),
                observable=True,
                registration_error_cm=ERROR,
                displacement_cm=[l.dx, l.dy],
            )
            for l in expected.links
        ]
        result = evaluate_change(
            release_id="fixture-update",
            versions=(1, 2),
            artifacts=(base.dataset, digest(encode([v.dataset for v in available]))),
            cells=(cell,),
            as_of_ns=now,
            max_age_ns=AGE,
            source="fixture",
            surveys=rows,
        )
        if result.events[0].conclusion != expected.state:
            raise ValueError("snapshot baseline drift")


@dataclass(frozen=True)
class Prediction:
    first: dict[str, Answer]
    second: dict[str, Answer]
    control: dict[str, Answer]
    final: dict[str, Answer]
    touched: tuple[tuple[str, ...], ...]


def predict(
    prefix: tuple[Visit, ...],
    background: tuple[Visit, ...],
    chosen: Visit,
    method: Method,
) -> Prediction:
    base = prefix[0]
    index = RevisionIndex(base, method)
    batches = (prefix[1:-1], prefix[-1:], (*background, chosen))
    available: tuple[Visit, ...] = ()
    previous: dict[str, Answer] = {}
    reports = []
    touched = []
    for batch, now in zip(batches, CLOCKS):
        available += batch
        result = index.update(batch, now)
        ref = rebuild(base, available, now, previous, method=method)
        if ref != result:
            raise ValueError("indexed results diverged from complete sweep")
        if method == "snapshot":
            snapshot_check(base, available, now, result)
        reports.append(result)
        touched.append(index.recomputed)
        previous = result
    control = rebuild(base, available[:-1], CLOCKS[-1], reports[1], method=method)
    return Prediction(reports[0], reports[1], control, reports[2], tuple(touched))


def score(
    p: Prediction, pins: list[str], labels: dict[str, int | None]
) -> Counter[str]:
    counts: Counter[str] = Counter(
        requests=len(pins),
        resolved=resolved(p.final),
        unresolved=len(pins) - resolved(p.final),
        control=resolved(p.control),
        delta=resolved(p.final) - resolved(p.control),
        true_returns=sum(v is not None for v in labels.values()),
    )
    for i, k in enumerate(pins):
        final = p.final[k]
        if final.state != UNKNOWN:
            counts["correct" if final.state == TRUTH[i] else "false"] += 1
        for before, after in ((p.first[k], p.second[k]), (p.second[k], final)):
            if before.state != after.state:
                if after.state == UNKNOWN:
                    counts["expired" if not after.links else "withdrawals"] += 1
                else:
                    counts[
                        "correct_revisions"
                        if after.state == TRUTH[i]
                        else "false_revisions"
                    ] += 1
        for link in final.links:
            if link.ambiguous:
                counts["ambiguous"] += 1
            else:
                counts["assigned"] += 1
                if labels[link.acquisition] != i:
                    counts["false_merges"] += 1
        for key, truth in labels.items():
            if truth == i and not any(
                l.acquisition == key and not l.ambiguous for l in final.links
            ):
                counts["false_splits"] += 1
    return counts


def simulate(
    root: Path, seed: int, prefix: tuple[Visit, ...]
) -> list[dict[str, object]]:
    base = prefix[0]
    pins = [p.feature for p in sorted(base.echoes, key=lambda e: e.xy)]
    second = rebuild(base, prefix[1:], CLOCKS[1], {})
    offers, plans = choices(base, second, CLOCKS[1], seed)
    equal = [o for o in offers if o.cost == BUDGET]
    if len(equal) < 2:
        raise ValueError("need two independent equal-cost options")
    plans["oldest_equal"] = min(equal, key=lambda o: o.last_ns)
    plans["uniform_equal"] = Random(seed).choice(equal)
    contracts = {
        k: draft(base, o, CLOCKS[1], second[o.pin].event).to_dict()
        for k, o in plans.items()
    }
    seal = encode(
        {
            "offers": offers,
            "plans": plans,
            "drafts": contracts,
            "seed": seed,
            "families": FAMILIES,
        }
    )
    write_once(root / "choices.json", seal)
    rows = []
    for n, family in enumerate(FAMILIES):
        folder = root / f"held{n}"
        folder.mkdir()
        background: tuple[Visit, ...] = ()
        if family in ("redundant", "conflict"):
            background = (observe(folder, "back", "rig7", 77, 94, (MOVED[1],), seed),)
        pool: dict[Offer, Visit] = {}
        truth: dict[str, int | None] = {}
        for j, o in enumerate(offers):
            target = pins.index(o.pin)
            point = MOVED[target]
            label: int | None = target
            if family == "screened":
                point, label = SCREEN, None
            elif target == 1 and family == "conflict":
                point, label = (0.6, 10.0), None
            elif target == 1 and family == "midpoint":
                point, label = (-0.7, 9.0), None
            # Each arm receives an isolated store with only its selected capture.
            slot = folder / f"slot{j}"
            slot.mkdir()
            visit = observe(slot, f"visit{j}", o.rig, 90, 93, (point,), seed + j)
            pool[o] = visit
            truth[visit.acquisition] = label
        write_once(folder / "pool.json", encode([v.mcap for v in pool.values()]))
        predictions = {
            (policy, method): predict(prefix, background, pool[offer], method)
            for policy, offer in plans.items()
            for method in METHODS
        }
        if seal != (root / "choices.json").read_bytes():
            raise ValueError("selection changed after reveal")
        write_once(
            folder / "predictions.json",
            encode(
                [
                    {"policy": k, "method": m, "prediction": p}
                    for (k, m), p in predictions.items()
                ]
            ),
        )
        # Only the scorer sees correspondence labels or reference displacements.
        write_once(folder / "truth.json", encode({"geometry": TRUTH, "visits": truth}))
        for (policy, method), p in predictions.items():
            selected = plans[policy]
            response = pool[selected]
            labels: dict[str, int | None] = {
                v.acquisition: t for v, t in zip(prefix[3:], (2, 0, 1, 0))
            }
            labels.update({v.acquisition: 1 for v in background})
            labels[response.acquisition] = truth[response.acquisition]
            counts = score(p, pins, labels)
            counts["planned_atomic"] = selected.cost
            counts["realized_atomic"] = (
                selected.cost if response.received_ns <= CLOCKS[2] else 0
            )
            rows.append(
                {
                    "family": family,
                    "seed": seed,
                    "policy": policy,
                    "method": method,
                    "counts": dict(counts),
                    "choice_digest": digest(seal),
                    "selected_mcap": response.mcap,
                    "touched": [len(x) for x in p.touched],
                }
            )
    return rows


def aggregate(rows: list[dict[str, object]]) -> dict[str, dict[str, int]]:
    totals: dict[str, Counter[str]] = {}
    for row in rows:
        key = f"{row['policy']}/{row['method']}"
        values = row["counts"]
        if not isinstance(values, dict):
            raise TypeError("expected counts")
        total = totals.setdefault(
            key,
            Counter(
                false_revisions=0,
                correct_revisions=0,
                false_merges=0,
                false_splits=0,
                withdrawals=0,
                false=0,
                ambiguous=0,
            ),
        )
        total.update(values)
    return {k: dict(v) for k, v in totals.items()}
