"""Budgeted selection of distinct verification cells using scheduling estimates."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

MAX_STATES = 2048
MAX_EXPANSIONS = 65_536


@dataclass(frozen=True, slots=True)
class Choice:
    cell: str
    cost: int
    resolution_bps: int


@dataclass(frozen=True, slots=True)
class Selection:
    cells: tuple[Choice, ...]
    upper_bound_bps: int
    cap_hit: bool
    peak_states: int
    expansions: int


def by_ratio(choices: tuple[Choice, ...], budget: int) -> tuple[Choice, ...]:
    """Consume the original priority order, skipping unaffordable cells."""
    selected = []
    for item in choices:
        if item.cost <= budget:
            selected.append(item)
            budget -= item.cost
    return tuple(selected)


def _relaxation(ranked: list[Choice], budget: int) -> tuple[int, int, int]:
    """Return the fractional bound and pivot ratio with a common denominator."""
    total = 0
    for item in ranked:
        if item.cost > budget:
            return (
                total * item.cost + budget * item.resolution_bps,
                item.resolution_bps,
                item.cost,
            )
        total += item.resolution_bps
        budget -= item.cost
    return total, 0, 1


def bounded_selection(
    choices: tuple[Choice, ...], budget: int, incumbent: tuple[Choice, ...]
) -> Selection:
    """Maximize summed resolution bps, then minimize spend, then prefer earlier cells.

    Inputs are distinct eligible cells in legacy output order. A bit per cell
    recovers the plan without retaining predecessor layers or indexing by money.
    """
    ranked = sorted(
        (item for item in choices if item.cost <= budget),
        key=lambda item: -Fraction(item.resolution_bps, item.cost),
    )
    if not ranked:
        return Selection((), 0, False, 1, 0)
    if len(incumbent) == len(ranked) or all(c.cost == ranked[0].cost for c in ranked):
        return Selection(
            incumbent, sum(c.resolution_bps for c in incumbent), False, 1, 0
        )

    bits = {item: 1 << i for i, item in enumerate(reversed(choices))}
    # Compare fallback solutions on the same deterministic objective as the frontier.
    best = max(
        (
            sum(c.resolution_bps for c in incumbent),
            -sum(c.cost for c in incumbent),
            sum(bits[c] for c in incumbent),
        ),
        max((c.resolution_bps, -c.cost, bits[c]) for c in ranked),
    )
    upper, price, scale = _relaxation(ranked, budget)
    # At the fractional pivot price, the best remaining choices can add
    # at most their positive surplus over price. Keep ties for cheaper plans.
    remaining_surplus = upper - price * budget
    # Sort by increasing spend, then decreasing yield and preference mask.
    frontier = [(0, 0, 0)]
    peak, expansions = 1, 0
    capped = False
    for item in ranked:
        if expansions + len(frontier) > MAX_EXPANSIONS:
            capped = True
            break
        expansions += len(frontier)
        bit = bits[item]
        remaining_surplus -= max(0, item.resolution_bps * scale - price * item.cost)
        required = best[0] * scale - price * budget - remaining_surplus
        merged = frontier + [
            (spent + item.cost, negative - item.resolution_bps, mask - bit)
            for spent, negative, mask in frontier
            if spent + item.cost <= budget
        ]
        merged.sort()
        frontier = []
        for state in merged:
            if frontier and state[1] >= frontier[-1][1]:
                continue
            if -state[1] * scale - price * state[0] < required:
                continue
            if len(frontier) == MAX_STATES:
                capped = True
                break
            frontier.append(state)
        peak = max(peak, len(frontier))
        spent, negative, mask = frontier[-1]
        best = max(best, (-negative, -spent, -mask))
        if capped:
            break

    selected = tuple(c for c in choices if bits[c] & best[2])
    # The integral objective permits flooring the bound only after pruning.
    bound = upper // scale if capped else best[0]
    return Selection(selected, bound, capped, peak, expansions)
