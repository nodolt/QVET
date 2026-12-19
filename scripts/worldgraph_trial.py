"""Run the complete private WorldGraph continuation from the checkout root."""

from __future__ import annotations

import json
import subprocess
import sys
from itertools import permutations
from pathlib import Path
from shutil import copytree
from tempfile import mkdtemp
from time import perf_counter

from qvet_autonomy.world.landmark_revision import (
    AGE,
    ERROR,
    GATE,
    NS,
    RevisionIndex,
    Visit,
    rebuild,
)
from qvet_autonomy.world.revisit_slot import BUDGET
from scripts.worldgraph_capture import (
    CACHED,
    cached_profile,
    digest,
    encode,
    intake,
    write_once,
)
from scripts.worldgraph_delivery import Arrival, Batch, Proof, files, receive, replay
from scripts.worldgraph_measure import measure
from scripts.worldgraph_scene import MOVED, START, generate
from scripts.worldgraph_score import (
    CLOCKS,
    FAMILIES,
    SEEDS,
    aggregate,
    initial,
    observe,
    simulate,
)

COMMAND = [sys.executable, "-B", "-m", "scripts.worldgraph_delivery"]


def compatibility() -> str:
    root = Path(".tmp/revisit-1218")
    data = subprocess.check_output(
        [
            sys.executable,
            "-B",
            "-m",
            "scripts.corridor_consumer",
            "offline",
            "route-a",
            "4",
            "44",
            "41",
            "45",
            "42",
            "--local-releases",
            str(root),
            "--survey-history",
            str(root / "history.json"),
            "--history-sha256",
            "f08e00c7f61522e1440cc1972d16a9cf5ed4259dabc3aae43010c55def432a9c",
            "--prior-checkpoint-sha256",
            "9b689eb74cffad68034e32e2df2af0b4ab942b4fd1fafbd30de75a13250336cb",
        ]
    ).rstrip()
    if (
        data != (root / "checkpoint-delivery.json").read_bytes()
        or digest(data)
        != "1415ce62552d00c10cd4330c628a6e00d167a0c195889c047542d767d7649acb"
    ):
        raise ValueError("legacy checkpoint changed")
    return digest(data)


def timeline(root: Path) -> tuple[tuple[Visit, ...], list[dict[str, object]]]:
    operator, buyer = root / "operator", root / "buyer"
    operator.mkdir()
    exchange = operator / "exchange"
    timeline_rows = []
    prefix: tuple[Visit, ...] = ()
    for version, now in enumerate(CLOCKS, 1):
        mission_id = None
        if version == 1:
            inputs = initial()[:-1]
        elif version == 2:
            inputs = initial()[-1:]
        else:
            # The completed R2 buyer process has already archived its selection.
            sealed = json.loads((buyer / "R2.json").read_bytes())
            selected = sealed["plans"]["directed"]
            mission_id = sealed["mission"]["mission_id"]
            pin = next(
                i
                for i, p in enumerate(sorted(prefix[0].echoes, key=lambda e: e.xy))
                if p.feature == selected["pin"]
            )
            inputs = ((int(selected["rig"][3:]), 90, (MOVED[pin],)),)
        arrivals = []
        start = perf_counter()
        for n, t, points in inputs:
            path = operator / f"s{n}.mcap"
            generate(path, f"rig{n}", t, points, 17)
            arrivals.append(
                Arrival(
                    session=path.stem,
                    rig=f"rig{n}",
                    received_ns=START + (t + 1) * NS if version == 1 else now - 2 * NS,
                )
            )
        batch = Batch(
            published_ns=now,
            arrivals=tuple(arrivals),
            directed=arrivals[0].session if version == 3 else None,
            mission_id=mission_id,
        )
        write_once(operator / f"batch{version}.json", encode(batch.model_dump()))
        if version == 2:
            subprocess.run([*COMMAND, "interrupt", str(operator), "2"], check=True)
        subprocess.run([*COMMAND, "publish", str(operator), str(version)], check=True)
        published = perf_counter()
        proof = files(exchange, version)[2].read_bytes()
        pin_hash = digest(proof)
        subprocess.run(
            [
                *COMMAND,
                "receive",
                str(exchange),
                str(version),
                "--buyer",
                str(buyer),
                "--trusted",
                pin_hash,
            ],
            check=True,
        )
        archived = json.loads((buyer / f"R{version}.json").read_bytes())
        row = {
            k: archived[k]
            for k in (
                "version",
                "manifest_sha256",
                "artifact_sha256",
                "proof_sha256",
                "checkpoint_sha256",
                "resolved",
                "recomputed",
            )
        }
        row.update(
            publish_ms=1000 * (published - start),
            buyer_ms=1000 * (perf_counter() - published),
        )
        if version == 2:
            stats = json.loads((operator / "s6.stats.json").read_bytes())
            if (
                stats["chunks"] != stats["replayed_chunks"]
                or stats["tile_version"] != 7
            ):
                raise ValueError("retry changed lineage")
            row["replayed_chunks"] = stats["replayed_chunks"]
        if version < 3:
            prefix += Proof.model_validate_json(proof).arrivals
        timeline_rows.append(row)
    archive = files(buyer, 1)
    original = digest(archive[2].read_bytes())
    copy = copytree(exchange, root / "inconsistent")
    p = files(copy, 2)[2]
    forged = Proof.model_validate_json(p.read_bytes()).model_copy(
        update={"previous": "0" * 64}
    )
    p.write_bytes(encode(forged.model_dump()))
    try:
        receive(copy, buyer, 2, digest(p.read_bytes()))
    except ValueError as exc:
        if "inconsistent history" not in str(exc):
            raise
    else:
        raise ValueError("accepted a rewritten history")
    if encode(replay(buyer, 1, original)) != (buyer / "R1.json").read_bytes():
        raise ValueError("archived buyer result lost")
    return prefix, timeline_rows


def check_order(prefix: tuple[Visit, ...]) -> int:
    base = prefix[0]
    first = prefix[1:-1]
    expected = rebuild(base, first, CLOCKS[0], {})
    final = rebuild(base, prefix[1:], CLOCKS[1], expected)
    total = 0
    for order in permutations(first):
        index = RevisionIndex(base)
        if index.update(order, CLOCKS[0]) != expected:
            raise ValueError("arrival-order dependency")
        if index.update(prefix[-1:], CLOCKS[1]) != final:
            raise ValueError("delayed result diverged")
        if index.update(prefix[-1:], CLOCKS[1]) != final or index.recomputed:
            raise ValueError("duplicate changed an answer")
        total += 1
    return total


def main() -> None:
    root = Path(mkdtemp(dir=".tmp", prefix="worldgraph-"))
    print(root, flush=True)
    legacy = compatibility()
    freeze = {
        "seeds": SEEDS,
        "families": FAMILIES,
        "budget": BUDGET,
        "error_cm": ERROR,
        "gate_cm": GATE,
        "age_ns": AGE,
        "clocks": CLOCKS,
        "sources": {
            str(f): digest(f.read_bytes())
            for f in [
                *sorted(Path("scripts").glob("worldgraph_*.py")),
                Path("qvet_autonomy/world/landmark_revision.py"),
                Path("qvet_autonomy/world/revisit_slot.py"),
                Path("qvet_autonomy/world/corridor_change.py"),
            ]
        },
    }
    write_once(root / "freeze.json", encode(freeze))
    cached = root / "recorded"
    cached.mkdir()
    _, recorded = intake(
        cached, CACHED / "capture-fuller-support.mcap", cached_profile(), START
    )
    write_once(cached / "operational.json", encode(recorded))
    prefix, timeline_rows = timeline(root)
    write_once(root / "releases.json", encode(timeline_rows))
    print("Verified buyer archive and rejected fork", flush=True)
    orders = check_order(prefix)
    rows = []
    for seed in SEEDS:
        folder = root / f"seed{seed}"
        folder.mkdir()
        if seed != 17:
            prefix = tuple(
                observe(
                    folder, f"s{n}", f"rig{n}", t, t + 1 if n != 6 else 80, points, seed
                )
                for n, t, points in initial()
            )
        rows.extend(simulate(folder, seed, prefix))
        print("Finished sealed seed", seed, flush=True)
    write_once(root / "scores.json", encode(rows))
    totals = aggregate(rows)
    summary = {
        "compatibility": legacy,
        "permutations": orders,
        "totals": totals,
        "freeze_sha256": digest((root / "freeze.json").read_bytes()),
        "scores_sha256": digest((root / "scores.json").read_bytes()),
    }
    write_once(root / "summary.json", encode(summary))
    write_once(root / "measurements.json", encode(measure(prefix)))
    print(json.dumps(totals["directed/unique"], sort_keys=True))


if __name__ == "__main__":
    main()
