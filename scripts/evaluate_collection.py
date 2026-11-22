"""Held-out synthetic fleet replay with equal upload and spend limits."""

from __future__ import annotations

import argparse
import json
import random
import statistics
from dataclasses import asdict, dataclass

from qvet_autonomy.collection.planner import (
    COLLECTION_POLICY,
    Opportunity,
    plan_collection,
)
from qvet_autonomy.rewards.capture_value import MIN_GAIN_BPS, CellValue, price_atomic

_HOUR = 3_600_000_000_000
_START = 48 * _HOUR
_SLOT = _HOUR // 4
_SLOTS = 24
_MIN_QUALITY = 3500
_BOUNTY = 180_000
_WIRE_LIMIT = 54_000
_SPEND_LIMIT = 120_000
_REFRESH_AGE = 6 * _HOUR
_HOLDOUT = tuple(range(100, 132))


@dataclass(frozen=True, slots=True)
class Visit:
    offer: Opportunity
    ready_slot: int
    measured_quality_bps: int


@dataclass(slots=True)
class Outcome:
    gain_bps: int = 0
    processed_uploads: int = 0
    wire_bytes: int = 0
    estimated_payout_atomic: int = 0
    accepted_uploads: int = 0
    rejected_uploads: int = 0
    unselected_opportunities: int = 0
    useful_cells: int = 0
    initial_stale_cells: int = 0
    stale_at_end: int = 0
    median_first_refresh_minutes: float | None = None


def scenario(
    seed: int,
) -> tuple[tuple[str, ...], dict[str, tuple[int, int]], tuple[Visit, ...]]:
    rng = random.Random(seed)
    cells = tuple(f"cell-{index}" for index in range(16 + seed % 5))
    baseline = {
        cell: (
            _START - rng.choice((1, 2, 7, 14, 24, 30)) * _HOUR,
            rng.randrange(4500, 10_001),
        )
        for cell in cells
        if rng.random() < 0.72
    }
    visits: list[Visit] = []
    for slot in range(_SLOTS):
        for device in range(6):
            index = (device * 3 + slot // (2 + device % 3)) % (len(cells) - 3)
            if (slot + seed + device) % (9 + device) == 0:
                index = len(cells) - 1 - device % 3
            observed = _START + slot * _SLOT
            quality = (
                rng.randint(1500, 9750)
                if rng.random() < 0.22
                else rng.randint(5600, 9900)
            )
            estimated = min(10_000, max(0, quality + rng.randint(-1500, 1500)))
            delayed = rng.randint(1, 3) if rng.random() < 0.23 else 0
            visits.append(
                Visit(
                    Opportunity(
                        f"{slot:02}-{device}",
                        cells[index],
                        observed,
                        estimated,
                        rng.randrange(7_000, 34_000),
                    ),
                    slot + delayed,
                    quality,
                )
            )
    return cells, baseline, tuple(visits)


def replay(
    cells: tuple[str, ...],
    prior: dict[str, tuple[int, int]],
    visits: tuple[Visit, ...],
    *,
    adaptive: bool,
) -> Outcome:
    history = dict(prior)
    initial_stale = {
        cell
        for cell in cells
        if cell not in prior or _START - prior[cell][0] >= _REFRESH_AGE
    }
    result = Outcome(initial_stale_cells=len(initial_stale))
    first_refresh: dict[str, int] = {}
    useful: set[str] = set()
    backlog: list[Visit] = []
    for slot in range(_SLOTS + 3):
        now = _START + slot * _SLOT
        backlog.extend(visit for visit in visits if visit.ready_slot == slot)
        allowance = _WIRE_LIMIT
        remaining = _SPEND_LIMIT - result.estimated_payout_atomic
        if adaptive:
            plan = plan_collection(
                tuple(item.offer for item in backlog),
                target_cells=cells,
                baseline=history,
                minimum_quality_bps=_MIN_QUALITY,
                bounty_atomic=_BOUNTY,
                now_ns=now,
                byte_budget=allowance,
                spend_budget_atomic=remaining,
            )
            by_id = {item.offer.opportunity_id: item for item in backlog}
            proposed = [by_id[item.opportunity_id] for item in plan.selected]
        else:
            proposed = sorted(
                backlog, key=lambda item: (item.ready_slot, item.offer.opportunity_id)
            )
        for visit in proposed:
            offer = visit.offer
            if offer.wire_bytes > allowance:
                continue
            backlog.remove(visit)
            allowance -= offer.wire_bytes
            result.wire_bytes += offer.wire_bytes
            result.processed_uploads += 1
            previous = history.get(offer.cell)
            value = CellValue(
                offer.cell,
                offer.observed_at_ns,
                visit.measured_quality_bps,
                None if previous is None else previous[0],
                0 if previous is None else previous[1],
            )
            amount = price_atomic(_BOUNTY, len(cells), (value,))
            if (
                visit.measured_quality_bps < _MIN_QUALITY
                or value.gain_bps < MIN_GAIN_BPS
                or amount == 0
                or amount > remaining
            ):
                result.rejected_uploads += 1
                continue
            remaining -= amount
            result.estimated_payout_atomic += amount
            result.accepted_uploads += 1
            result.gain_bps += value.gain_bps
            useful.add(offer.cell)
            history[offer.cell] = (offer.observed_at_ns, visit.measured_quality_bps)
            if offer.cell in initial_stale:
                first_refresh.setdefault(offer.cell, (now - _START) // 60_000_000_000)
    end = _START + (_SLOTS + 2) * _SLOT
    result.useful_cells = len(useful)
    result.stale_at_end = sum(
        cell not in history or end - history[cell][0] >= _REFRESH_AGE for cell in cells
    )
    result.unselected_opportunities = len(backlog)
    if first_refresh:
        result.median_first_refresh_minutes = statistics.median(first_refresh.values())
    return result


def evaluate() -> dict[str, object]:
    results: dict[bool, list[dict[str, int | float | None]]] = {False: [], True: []}
    for seed in _HOLDOUT:
        cells, prior, visits = scenario(seed)
        for use_adaptive in (False, True):
            results[use_adaptive].append(
                asdict(replay(cells, prior, visits, adaptive=use_adaptive))
            )

    def summary(group: list[dict[str, int | float | None]]) -> dict[str, int | float]:
        totals: dict[str, int | float] = {
            key: sum(int(item[key] or 0) for item in group)
            for key in group[0]
            if key != "median_first_refresh_minutes"
        }
        totals["gain_bps_per_mib"] = round(
            totals["gain_bps"] * 1024**2 / totals["wire_bytes"], 2
        )
        totals["atomic_per_useful_cell"] = int(
            totals["estimated_payout_atomic"]
        ) // int(totals["useful_cells"])
        latencies = [
            value
            for item in group
            if (value := item["median_first_refresh_minutes"]) is not None
        ]
        totals["median_first_refresh_minutes"] = statistics.median(latencies)
        return totals

    fifo, adaptive = summary(results[False]), summary(results[True])
    gates = {
        "at_least_10pct_higher_gain_per_byte": adaptive["gain_bps_per_mib"]
        >= 1.1 * fifo["gain_bps_per_mib"],
        "at_least_90pct_total_gain": adaptive["gain_bps"] >= 0.9 * fifo["gain_bps"],
        "no_more_stale_cells": adaptive["stale_at_end"] <= fifo["stale_at_end"],
        "no_higher_spend": adaptive["estimated_payout_atomic"]
        <= fifo["estimated_payout_atomic"],
    }
    return {
        "evidence": "synthetic_fleet_replay",
        "policy": COLLECTION_POLICY,
        "holdout_seed_range": [_HOLDOUT[0], _HOLDOUT[-1]],
        "scenarios": len(_HOLDOUT),
        "upload_bytes_per_slot": _WIRE_LIMIT,
        "spend_atomic_per_scenario": _SPEND_LIMIT,
        "fifo": fifo,
        "adaptive": adaptive,
        "gates": gates,
        "passes_synthetic_gate": all(gates.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-gate", action="store_true")
    args = parser.parse_args()
    output = evaluate()
    print(json.dumps(output, sort_keys=True))
    if args.require_gate and not output["passes_synthetic_gate"]:
        raise SystemExit(1)
