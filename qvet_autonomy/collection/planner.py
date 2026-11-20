"""Advisory ranking of candidate uploads against finalized mission coverage."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from qvet_autonomy.rewards.capture_value import (
    BPS,
    MIN_GAIN_BPS,
    REFRESH_WINDOW_NS,
    CellValue,
    price_atomic,
)

COLLECTION_POLICY = "marginal-upload/1"
MAX_OPPORTUNITIES = 256


@dataclass(frozen=True, slots=True)
class Opportunity:
    opportunity_id: str
    cell: str
    observed_at_ns: int
    expected_quality_bps: int
    wire_bytes: int

    def __post_init__(self) -> None:
        if (
            not self.opportunity_id
            or len(self.opportunity_id) > 128
            or not self.cell
            or len(self.cell) > 32
            or type(self.observed_at_ns) is not int
            or not 0 <= self.observed_at_ns < 2**63
            or type(self.expected_quality_bps) is not int
            or not 0 <= self.expected_quality_bps <= BPS
            or type(self.wire_bytes) is not int
            or not 0 < self.wire_bytes <= 64 * 1024 * 1024
        ):
            raise ValueError("invalid collection opportunity")


@dataclass(frozen=True, slots=True)
class Selection:
    opportunity_id: str
    gain_bps: int
    wire_bytes: int
    estimated_atomic: int


@dataclass(frozen=True, slots=True)
class CollectionPlan:
    selected: tuple[Selection, ...]
    reasons: dict[str, str]
    total_bytes: int
    estimated_atomic: int


def plan_collection(
    candidates: tuple[Opportunity, ...],
    *,
    target_cells: tuple[str, ...],
    baseline: dict[str, tuple[int, int]],
    minimum_quality_bps: int,
    bounty_atomic: int,
    now_ns: int,
    byte_budget: int,
    spend_budget_atomic: int,
) -> CollectionPlan:
    if (
        not target_cells
        or len(set(target_cells)) != len(target_cells)
        or len(candidates) > MAX_OPPORTUNITIES
        or len({item.opportunity_id for item in candidates}) != len(candidates)
        or type(minimum_quality_bps) is not int
        or not 0 <= minimum_quality_bps <= BPS
        or any(
            type(value) is not int or value < 0
            for value in (now_ns, byte_budget, spend_budget_atomic)
        )
        or type(bounty_atomic) is not int
        or not 0 < bounty_atomic < 2**53
        or any(
            not 0 <= time_ns <= now_ns or not 0 <= quality <= BPS
            for time_ns, quality in baseline.values()
        )
    ):
        raise ValueError("invalid collection plan terms")
    targets = frozenset(target_cells)
    reasons: dict[str, str] = {}
    ranked: list[tuple[Opportunity, int, int]] = []
    for candidate in candidates:
        ident = candidate.opportunity_id
        if candidate.cell not in targets:
            reasons[ident] = "OUTSIDE_MISSION"
            continue
        if not 0 <= now_ns - candidate.observed_at_ns <= REFRESH_WINDOW_NS:
            reasons[ident] = "STALE_OR_FUTURE_INPUT"
            continue
        if candidate.expected_quality_bps < minimum_quality_bps:
            reasons[ident] = "BELOW_MINIMUM_QUALITY"
            continue
        previous = baseline.get(candidate.cell)
        value = CellValue(
            candidate.cell,
            candidate.observed_at_ns,
            candidate.expected_quality_bps,
            None if previous is None else previous[0],
            0 if previous is None else previous[1],
        )
        cost = price_atomic(bounty_atomic, len(targets), (value,))
        if value.gain_bps < MIN_GAIN_BPS or cost == 0:
            reasons[ident] = "LOW_MARGINAL_VALUE"
            continue
        ranked.append((candidate, value.gain_bps, cost))
    ranked.sort(
        key=lambda row: (
            -Fraction(row[1], row[0].wire_bytes),
            -row[1],
            row[0].opportunity_id,
        )
    )
    selected: list[Selection] = []
    cells: set[str] = set()
    used_bytes = spent = 0
    for candidate, gain, cost in ranked:
        ident = candidate.opportunity_id
        if candidate.cell in cells:
            reasons[ident] = "CELL_ALREADY_SELECTED"
        elif used_bytes + candidate.wire_bytes > byte_budget:
            reasons[ident] = "BYTE_LIMIT"
        elif spent + cost > spend_budget_atomic:
            reasons[ident] = "ESTIMATED_SPEND_LIMIT"
        else:
            selected.append(Selection(ident, gain, candidate.wire_bytes, cost))
            cells.add(candidate.cell)
            used_bytes += candidate.wire_bytes
            spent += cost
    return CollectionPlan(tuple(selected), reasons, used_bytes, spent)
