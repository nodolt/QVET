"""Offline per-pin decisions from independent, calibrated capture datasets."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from math import hypot
from typing import Literal

import h3  # type: ignore[import-untyped]

from qvet_autonomy.contracts._base import deterministic_id, serialize_value
from qvet_autonomy.localization.geo import enu_to_wgs84
from qvet_autonomy.world.corridor_change import (
    ChangeContract,
    Digest,
    Identifier,
    Nanoseconds,
    SurveyEvidence,
    _conclusion,
)

NS = 1_000_000_000
AGE = 55 * NS
GATE = 145
ERROR = 10
UNKNOWN = "insufficient_observation"
Method = Literal["snapshot", "nearest", "unique"]


class Echo(ChangeContract):
    feature: Identifier
    xyz: tuple[float, float, float]
    last_ns: Nanoseconds
    scans: int

    @property
    def xy(self) -> tuple[int, int]:
        return round(self.xyz[0] * 100), round(self.xyz[1] * 100)


class Visit(ChangeContract):
    session: Identifier
    rig: Identifier
    acquisition: Digest
    mcap: Digest
    dataset: Digest
    calibration: Digest
    chunks: tuple[Digest, ...]
    origin: tuple[float, float, float]
    start_ns: Nanoseconds
    end_ns: Nanoseconds
    received_ns: Nanoseconds
    echoes: tuple[Echo, ...]

    def cell(self, echo: Echo) -> str:
        lat, lon, _ = enu_to_wgs84(*echo.xyz, *self.origin)
        return str(h3.latlng_to_cell(lat, lon, 12))


@dataclass(frozen=True)
class Link:
    acquisition: str
    feature: str
    rig: str
    at_ns: int
    dx: int
    dy: int
    ambiguous: bool


@dataclass(frozen=True)
class Answer:
    state: str
    reason: str
    links: tuple[Link, ...]
    expires_ns: int | None
    event: str
    supersedes: str | None


def resolve(pin: str, links: list[Link], now: int, prior: Answer | None) -> Answer:
    active = tuple(
        sorted(
            (l for l in links if now - AGE <= l.at_ns <= now),
            key=lambda l: (l.at_ns, l.acquisition, l.feature),
        )
    )
    if any(l.ambiguous for l in active):
        state, reason = UNKNOWN, "non_unique_correspondence"
    else:
        # The trial verifies each mount separately. Only the resulting common
        # registration profile is shared. Each simulated rig has its own crew.
        profile = deterministic_id("qvet.fixture_enu/1", ERROR, length=64)
        rows = [
            SurveyEvidence(
                cell=pin,
                digest=l.acquisition,
                operator=l.rig,
                device=l.rig,
                independence_group=l.rig,
                observed_at_ns=l.at_ns,
                frame="local_enu",
                calibration_sha256=profile,
                observable=True,
                registration_error_cm=ERROR,
                displacement_cm=[l.dx, l.dy],
            )
            for l in active
        ]
        state, reason, _ = _conclusion(rows, as_of_ns=now, max_age_ns=AGE)
    if prior and (state, reason, active) == (prior.state, prior.reason, prior.links):
        return prior
    parent = prior.event if prior else None
    event = deterministic_id(
        "qvet.landmark_revision/1",
        serialize_value((pin, active, state, reason, parent)),
    )
    return Answer(
        state,
        reason,
        active,
        active[0].at_ns + AGE + 1 if active else None,
        event,
        parent,
    )


class RevisionIndex:
    """Immutable baseline, bounded ENU search across H3 edges, one vote per visit."""

    def __init__(self, baseline: Visit, method: Method = "unique") -> None:
        self.base = baseline
        self.method = method
        self.pins = {e.feature: e for e in baseline.echoes}
        if not self.pins or len(self.pins) != len(baseline.echoes):
            raise ValueError("expected unique baseline pins")
        self.bins: dict[tuple[int, int], list[Echo]] = defaultdict(list)
        for e in baseline.echoes:
            x, y = e.xy
            self.bins[x // GATE, y // GATE].append(e)
        self.seen = {baseline.acquisition: baseline}
        self.links: dict[str, list[Link]] = defaultdict(list)
        self.answers: dict[str, Answer] = {}
        self.now = 0
        self.recomputed: tuple[str, ...] = ()

    @classmethod
    def resume(
        cls, history: tuple[Visit, ...], answers: dict[str, Answer], now: int
    ) -> RevisionIndex:
        """Restore only active links. Expired links cannot re-enter a later window."""
        index = cls(history[0])
        if answers.keys() != index.pins.keys():
            raise ValueError("incomplete pin snapshot")
        index.seen.update((v.acquisition, v) for v in history)
        for key, value in answers.items():
            index.links[key] = list(value.links)
        index.answers = answers.copy()
        index.now = now
        return index

    def associate(self, visit: Visit) -> dict[str, Link]:
        options: dict[str, list[tuple[float, str, Echo, int, int]]] = defaultdict(list)
        degree: dict[str, int] = defaultdict(int)
        for echo in visit.echoes:
            x, y = echo.xy
            for i in range(x // GATE - 1, x // GATE + 2):
                for j in range(y // GATE - 1, y // GATE + 2):
                    for pin in self.bins.get((i, j), []):
                        u, v = pin.xy
                        d = hypot(x - u, y - v)
                        if d > GATE or (
                            self.method == "snapshot"
                            and self.base.cell(pin) != visit.cell(echo)
                        ):
                            continue
                        options[pin.feature].append(
                            (d, echo.feature, echo, x - u, y - v)
                        )
                        degree[echo.feature] += 1
        matches = {}
        for key, candidates in options.items():
            _, name, point, dx, dy = min(candidates, key=lambda item: item[:2])
            ambiguous = self.method == "unique" and (
                len(candidates) > 1 or degree[name] > 1
            )
            matches[key] = Link(
                visit.acquisition, name, visit.rig, point.last_ns, dx, dy, ambiguous
            )
        return matches

    def update(
        self,
        arrivals: tuple[Visit, ...],
        now: int,
        *,
        observation_cutoff: int | None = None,
    ) -> dict[str, Answer]:
        cutoff = now if observation_cutoff is None else observation_cutoff
        if not self.now <= cutoff <= now:
            raise ValueError("invalid decision clock")
        # Validate the whole batch before mutating the index.
        fresh: dict[str, Visit] = {}
        for visit in arrivals:
            if (
                visit.origin != self.base.origin
                or not self.base.end_ns < visit.start_ns <= visit.end_ns <= cutoff
                or not visit.end_ns <= visit.received_ns <= now
                or len({e.feature for e in visit.echoes}) != len(visit.echoes)
                or any(
                    not visit.start_ns <= e.last_ns <= visit.end_ns or e.scans < 3
                    for e in visit.echoes
                )
            ):
                raise ValueError("invalid frame, time or support")
            old = self.seen.get(visit.acquisition) or fresh.get(visit.acquisition)
            if old and old != visit:
                raise ValueError("conflicting acquisition replay")
            if not old:
                fresh[visit.acquisition] = visit
        dirty = (
            set(self.pins)
            if not self.answers
            else {
                k
                for k, v in self.answers.items()
                if v.expires_ns is not None and v.expires_ns <= cutoff
            }
        )
        for visit in fresh.values():
            for key, link in self.associate(visit).items():
                self.links[key].append(link)
                dirty.add(key)
        self.seen.update(fresh)
        self.recomputed = tuple(sorted(dirty))
        out = self.answers.copy()
        for key in self.recomputed:
            out[key] = resolve(key, self.links[key], cutoff, self.answers.get(key))
        self.answers = out
        self.now = cutoff
        return out


def rebuild(
    base: Visit,
    available: tuple[Visit, ...],
    now: int,
    prior: dict[str, Answer],
    *,
    cutoff: int | None = None,
    method: Method = "unique",
) -> dict[str, Answer]:
    """Discard the entire index and reconstruct every pin from available observations."""
    through = now if cutoff is None else cutoff
    # Independent x-sweep reference, with no bins, incremental links or expiry cache.
    pins = sorted(base.echoes, key=lambda e: e.xy)
    links: dict[str, list[Link]] = defaultdict(list)
    seen: dict[str, Visit] = {}
    for v in available:
        if v.received_ns > now or v.end_ns > through or v.origin != base.origin:
            raise ValueError("outside reference window")
        if v.acquisition in seen:
            if seen[v.acquisition] != v:
                raise ValueError("conflicting acquisition replay")
            continue
        seen[v.acquisition] = v
        points = sorted(v.echoes, key=lambda e: e.xy)
        xs = [e.xy[0] for e in points]
        matches: dict[str, list[tuple[float, str, Echo, int, int]]] = defaultdict(list)
        counts: dict[str, int] = defaultdict(int)
        for pin in pins:
            x, y = pin.xy
            for p in points[bisect_left(xs, x - GATE) : bisect_right(xs, x + GATE)]:
                a, b = p.xy
                if (a - x) ** 2 + (b - y) ** 2 > GATE**2:
                    continue
                if method == "snapshot" and base.cell(pin) != v.cell(p):
                    continue
                matches[pin.feature].append(
                    (hypot(a - x, b - y), p.feature, p, a - x, b - y)
                )
                counts[p.feature] += 1
        for k, group in matches.items():
            _, name, point, dx, dy = min(group, key=lambda e: e[:2])
            ambiguous = method == "unique" and (len(group) != 1 or counts[name] != 1)
            links[k].append(
                Link(v.acquisition, name, v.rig, point.last_ns, dx, dy, ambiguous)
            )
    return {
        pin.feature: resolve(
            pin.feature, links[pin.feature], through, prior.get(pin.feature)
        )
        for pin in pins
    }
