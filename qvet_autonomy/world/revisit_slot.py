"""Select one private fixture revisit using only the last published snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, hypot
from random import Random

from qvet_autonomy.contracts._base import deterministic_id, serialize_value
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.world.landmark_revision import NS, UNKNOWN, Answer, Visit

BUDGET = 3000
WINDOW = 18 * NS


@dataclass(frozen=True)
class Offer:
    pin: str
    rig: str
    cost: int
    ready_ns: int
    visible_bps: int
    independent: bool
    last_ns: int


def choices(
    base: Visit, answers: dict[str, Answer], now: int, seed: int
) -> tuple[list[Offer], dict[str, Offer]]:
    offers = []
    for e in sorted(base.echoes, key=lambda p: hypot(*p.xy)):
        answer = answers[e.feature]
        # This single slot needs one fresh, unambiguous corroboration partner.
        if (
            answer.state != UNKNOWN
            or len(answer.links) != 1
            or answer.links[0].ambiguous
        ):
            continue
        witness = answer.links[0]
        distance = hypot(*e.xy)
        # Staged vehicles cover 20 m per route block at 5 m/s. Independent
        # mobilization adds one block of cost and two seconds of lead time.
        for rig in ("rig8", witness.rig):
            independent = rig != witness.rig
            cost = 1000 * (1 + ceil(distance / 2000) + int(independent))
            ready = now + (2 + ceil(distance / 500) + 2 * int(independent)) * NS
            visibility = max(0, min(10000, e.scans * 2000) - round(distance * 2))
            if cost <= BUDGET and ready < min(now + WINDOW, answer.expires_ns or 0):
                offers.append(
                    Offer(
                        e.feature,
                        rig,
                        cost,
                        ready,
                        visibility,
                        independent,
                        witness.at_ns,
                    )
                )
    if not offers:
        raise ValueError("no feasible verification slot")
    return offers, {
        "directed": max(
            offers, key=lambda o: Fraction(o.visible_bps * int(o.independent), o.cost)
        ),
        "oldest": min(offers, key=lambda o: (o.last_ns, o.cost)),
        "uniform": Random(seed).choice(offers),
    }


def draft(base: Visit, offer: Offer, now: int, event: str) -> MappingMissionV1:
    target = next(p for p in base.echoes if p.feature == offer.pin)
    return MappingMissionV1(
        mission_id=deterministic_id(
            "qvet.fixture_slot/1", serialize_value((event, offer, now))
        ),
        campaign_id="fixture-corridor",
        target_h3_cells=(base.cell(target),),
        valid_from_ns=now,
        valid_until_ns=now + WINDOW,
        minimum_quality=0.8,
        currency="USDC",
        budget_atomic=offer.cost,
        max_bounty_atomic=offer.cost,
        status="DRAFT",
        created_at_ns=now,
    )
