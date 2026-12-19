"""One private, three-release experiment. Run publisher and buyer in separate processes."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import deterministic_id
from qvet_autonomy.localization.geo import enu_to_wgs84
from qvet_autonomy.world.corridor_change import (
    ChangeContract,
    Digest,
    Identifier,
    Nanoseconds,
)
from qvet_autonomy.world.landmark_revision import (
    AGE,
    ERROR,
    GATE,
    UNKNOWN,
    Answer,
    RevisionIndex,
    Visit,
    rebuild,
)
from qvet_autonomy.world.revisit_slot import BUDGET, WINDOW, choices, draft
from qvet_autonomy.world.store import WorldGraphStore
from scripts.corridor_consumer import evidence_bytes, inspect_landmarks
from scripts.worldgraph_capture import (
    OWNER,
    digest,
    encode,
    intake,
    profile,
    write_once,
)

ROUTE = "fixture-update"


class Arrival(ChangeContract):
    session: Identifier
    rig: Identifier
    received_ns: Nanoseconds


class Batch(ChangeContract):
    published_ns: Nanoseconds
    arrivals: tuple[Arrival, ...]
    directed: Identifier | None = None
    mission_id: Identifier | None = None


class Proof(ChangeContract):
    source: Literal["fixture"] = "fixture"
    version: int
    previous: Digest | None
    manifest: Digest
    arrivals: tuple[Visit, ...]
    directed: Identifier | None
    mission_id: Identifier | None
    answers: dict[str, Answer]
    recomputed: tuple[str, ...]
    plan_sha256: Digest | None


def checkpoint(raw: bytes) -> str:
    # The proof commits to its predecessor, release bytes, worker evidence,
    # per-pin decisions and the plan frozen before the next upload.
    return deterministic_id("qvet.fixture_delivery/1", digest(raw), length=64)


def files(folder: Path, v: int) -> tuple[Path, Path, Path]:
    return (
        folder / f"v{v}-manifest.json",
        folder / f"v{v}.geojson",
        folder / f"v{v}-proof.json",
    )


def bind(
    manifest: bytes, artifact: bytes, proof: Proof, visits: tuple[Visit, ...]
) -> int:
    if digest(manifest) != proof.manifest:
        raise ValueError("manifest mismatch")
    details = json.loads(manifest)
    published = int(details["published_at_ns"])
    if (
        details["source"] != "fixture"
        or details["policy"] != "private"
        or len(details["tiles"]) != 1
    ):
        raise ValueError("expected a private fixture tile")
    inspect_landmarks(
        details,
        artifact,
        ROUTE,
        proof.version,
        (-180, -90, 180, 90),
        as_of_ns=published,
        max_age_ns=AGE,
    )
    tile = details["tiles"][0]
    expected: dict[str, tuple[int, list[float]]] = {}
    chunks: list[str] = []
    if (
        len({v.acquisition for v in visits}) != len(visits)
        or len({v.session for v in visits}) != len(visits)
        or sorted(tile["input_session_ids"]) != sorted(v.session for v in visits)
        or int(details["observation_from_ns"]) != min(v.start_ns for v in visits)
        or int(details["observation_to_ns"]) != max(v.end_ns for v in visits)
    ):
        raise ValueError("inconsistent capture lineage")
    for v in visits:
        lat, lon, alt = v.origin
        if (
            v.calibration != profile(v.rig).sha256
            or not v.start_ns <= v.end_ns <= v.received_ns <= published
            or not tile["tile_id"].startswith(f"tile:enu:{lat:.6f}:{lon:.6f}:")
            or alt != 0
            or not v.chunks
            or not v.echoes
        ):
            raise ValueError("invalid fixture calibration or clock")
        chunks.extend(f"{v.session}:chunk:{i:06d}" for i in range(len(v.chunks)))
        for e in v.echoes:
            if not v.start_ns <= e.last_ns <= v.end_ns or e.scans < 3:
                raise ValueError("invalid return support")
            a, b, c = enu_to_wgs84(*e.xyz, *v.origin)
            key = f"{tile['tile_id']}:{e.feature}:0"
            if key not in expected or expected[key][0] < e.last_ns:
                expected[key] = (e.last_ns, [round(b, 7), round(a, 7), round(c, 3)])
    features = json.loads(artifact)["features"]
    actual = {
        p["id"]: (int(p["properties"]["last_seen_ns"]), p["geometry"]["coordinates"])
        for p in features
    }
    if (
        sorted(chunks) != sorted(tile["input_chunk_ids"])
        or expected != actual
        or len(actual) != len(features)
    ):
        raise ValueError("proof does not explain released features")
    return published


def resolved(answers: dict[str, Answer]) -> int:
    return sum(a.state != UNKNOWN for a in answers.values())


def replay(folder: Path, version: int, trusted: str) -> dict[str, object]:
    """Recompute from the archived prefix and the new, independently pinned proof."""
    visits: tuple[Visit, ...] = ()
    previous: str | None = None
    prior: dict[str, Answer] = {}
    last = 0
    result: dict[str, object] = {}
    if version not in (1, 2, 3):
        raise ValueError("expected R1, R2 or R3")
    for i in range(1, version + 1):
        manifest, artifact, raw = (evidence_bytes(p) for p in files(folder, i))
        proof = Proof.model_validate_json(raw)
        if (
            proof.previous != previous
            or proof.version != i
            or (i == version and digest(raw) != trusted)
        ):
            raise ValueError("inconsistent history or proof digest")
        if (
            not proof.arrivals
            or (i == 3) != (proof.directed is not None)
            or (i == 3) != (proof.mission_id is not None)
        ):
            raise ValueError("invalid delivery sequence")
        visits += proof.arrivals
        now = bind(manifest, artifact, proof, visits)
        if now <= last or any(v.received_ns <= last for v in proof.arrivals):
            raise ValueError("publication or receipt clock regressed")
        base = visits[0]
        if i == 1:
            index = RevisionIndex(base)
        before = prior
        current = index.update(proof.arrivals[1:] if i == 1 else proof.arrivals, now)
        if (
            current != proof.answers
            or proof.recomputed != index.recomputed
            or current != rebuild(base, visits[1:], now, before)
        ):
            raise ValueError("incremental result diverged")
        if (i == 2) != (proof.plan_sha256 is not None):
            raise ValueError("invalid plan sequence")
        result = {
            "version": i,
            "publication_ns": now,
            "manifest_sha256": proof.manifest,
            "proof_sha256": digest(raw),
            "artifact_sha256": digest(artifact),
            "frame": "local_enu",
            "origin": base.origin,
            "registration_cm": ERROR,
            "gate_cm": GATE,
            "max_age_ns": AGE,
            "answers": current,
            "resolved": resolved(current),
            "recomputed": index.recomputed,
        }
        if last:
            old_window = tuple(v for v in visits[1:] if v.end_ns <= last)
            revised = rebuild(base, old_window, now, before, cutoff=last)
            result["reassessed_through_ns"] = last
            result["reassessed"] = revised
            result["difference"] = [
                {
                    "pin": k,
                    "published": old.state,
                    "reassessed": revised[k].state,
                    "current": current[k].state,
                    "reason": current[k].reason,
                    "age_only": old == revised[k]
                    and current[k] != old
                    and not any(l.at_ns > last for l in current[k].links),
                    "added": [
                        asdict(l) for l in current[k].links if l not in old.links
                    ],
                    "removed": [
                        asdict(l) for l in old.links if l not in current[k].links
                    ],
                }
                for k, old in sorted(before.items())
                if old != current[k] or old != revised[k]
            ]
        if i == 2:
            offers, plans = choices(base, current, now, 17)
            selected = plans["directed"]
            mission = draft(base, selected, now, current[selected.pin].event)
            if digest(encode((offers, plans, mission.to_dict()))) != proof.plan_sha256:
                raise ValueError("frozen plan mismatch")
            result.update(
                offers=offers, plans=plans, mission=mission.to_dict(), budget=BUDGET
            )
        if i == 3:
            responses = [v for v in proof.arrivals if v.session == proof.directed]
            if (
                len(responses) != 1
                or proof.mission_id != mission.mission_id
                or responses[0].rig != selected.rig
                or not mission.valid_from_ns
                < responses[0].start_ns
                <= responses[0].end_ns
                < mission.valid_until_ns
            ):
                raise ValueError("response does not match frozen draft")
            control = rebuild(
                base,
                tuple(v for v in visits[1:] if v.session != proof.directed),
                now,
                before,
            )
            result.update(
                without_directed=control,
                mission_id=mission.mission_id,
                resolved_without_directed=resolved(control),
                resolution_delta=resolved(current) - resolved(control),
                within_deadline=now < last + WINDOW,
                planned_atomic=selected.cost,
                realized_atomic=selected.cost,
            )
        previous = checkpoint(raw)
        result["checkpoint_sha256"] = previous
        last, prior = now, current
    return result


def publish(root: Path, version: int, interrupt: bool = False) -> None:
    batch = Batch.model_validate_json(evidence_bytes(root / f"batch{version}.json"))
    exchange = root / "exchange"
    exchange.mkdir(exist_ok=True)
    previous = None
    history: tuple[Visit, ...] = ()
    last = 0
    for earlier in range(1, version):
        past_manifest, artifact, raw = (
            evidence_bytes(p) for p in files(exchange, earlier)
        )
        prior = Proof.model_validate_json(raw)
        if prior.version != earlier or prior.previous != previous:
            raise ValueError("broken publisher history")
        history += prior.arrivals
        last = bind(past_manifest, artifact, prior, history)
        previous = checkpoint(raw)
    if not batch.arrivals or any(
        not last < r.received_ns <= batch.published_ns for r in batch.arrivals
    ):
        raise ValueError("invalid intake window")
    if version == 3:
        _, frozen = choices(history[0], prior.answers, last, 17)
        chosen = frozen["directed"]
        expected = draft(history[0], chosen, last, prior.answers[chosen.pin].event)
        if batch.mission_id != expected.mission_id or not any(
            a.session == batch.directed and a.rig == chosen.rig for a in batch.arrivals
        ):
            raise ValueError("unexpected draft response")
    elif batch.directed or batch.mission_id:
        raise ValueError("no prior draft")
    arrivals = []
    for row in batch.arrivals:
        if not row.session.isalnum():
            raise ValueError("invalid fixture session")
        v, stats = intake(
            root,
            root / f"{row.session}.mcap",
            profile(row.rig),
            row.received_ns,
            interrupt=interrupt,
        )
        if interrupt:
            return
        if v is None or v.session != row.session:
            raise ValueError("missing fixture observations")
        arrivals.append(v)
        (root / f"{row.session}.stats.json").write_bytes(encode(stats))
    index = (
        RevisionIndex.resume(history, prior.answers, last)
        if history
        else RevisionIndex(arrivals[0])
    )
    if any(
        v.session == batch.directed
        and not last < v.start_ns <= v.end_ns < last + WINDOW
        for v in arrivals
    ):
        raise ValueError("outside draft window")
    current = index.update(
        tuple(arrivals if history else arrivals[1:]), batch.published_ns
    )
    plan = None
    if version == 2:
        offers, plans = choices(index.base, current, batch.published_ns, 17)
        selected = plans["directed"]
        mission = draft(
            index.base, selected, batch.published_ns, current[selected.pin].event
        )
        plan = digest(encode((offers, plans, mission.to_dict())))
    with (
        EnterpriseStore(root / "access.db", root / "chunks") as access,
        WorldGraphStore(root / "tiles.db") as world,
    ):
        session = access.capture_session(OWNER, arrivals[-1].session)
        tile = world.latest(str(session.published_tile_id))
        spec = CorridorSpec(
            ROUTE,
            version,
            OWNER,
            "private",
            "fixture",
            "synthetic",
            ((tile.tile_id, tile.version),),
        )
        publish_corridor(access, world, spec, now_ns=batch.published_ns)
        with CorridorStore(access.path) as store:
            saved = store.read(OWNER, ROUTE, version)
        if saved is None:
            raise ValueError("publication unavailable")
    manifest, artifact, _ = saved
    proof = Proof(
        version=version,
        previous=previous,
        manifest=digest(manifest.encode()),
        arrivals=tuple(arrivals),
        directed=batch.directed,
        mission_id=batch.mission_id,
        answers=current,
        recomputed=index.recomputed,
        plan_sha256=plan,
    )
    bind(manifest.encode(), artifact, proof, history + tuple(arrivals))
    for path, data in zip(
        files(exchange, version),
        (manifest.encode(), artifact, encode(proof.model_dump())),
    ):
        write_once(path, data)


def receive(exchange: Path, buyer: Path, version: int, trusted: str) -> None:
    from tempfile import TemporaryDirectory

    buyer.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=buyer) as directory:
        stage = Path(directory)
        for i in range(1, version + 1):
            for p, q in zip(files(exchange, i), files(stage, i)):
                data = evidence_bytes(p)
                if i < version and data != evidence_bytes(buyer / p.name):
                    raise ValueError("publisher changed an archived release")
                q.write_bytes(data)
            if i < version:
                old = replay(stage, i, digest(files(stage, i)[2].read_bytes()))
                if encode(old) != evidence_bytes(buyer / f"R{i}.json"):
                    raise ValueError("archived checkpoint mismatch")
        report = replay(stage, version, trusted)
        for item in files(stage, version):
            write_once(buyer / item.name, item.read_bytes())
        write_once(buyer / f"R{version}.json", encode(report))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("publish", "interrupt", "receive"))
    parser.add_argument("root", type=Path)
    parser.add_argument("version", type=int, choices=(1, 2, 3))
    parser.add_argument("--buyer", type=Path)
    parser.add_argument("--trusted")
    args = parser.parse_args()
    if args.action == "receive":
        if not args.buyer or not args.trusted:
            parser.error("supply an independent buyer directory and proof digest")
        receive(args.root, args.buyer, args.version, args.trusted)
    else:
        publish(args.root, args.version, args.action == "interrupt")


if __name__ == "__main__":
    main()
