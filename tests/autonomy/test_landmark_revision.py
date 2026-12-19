"""Private MCAP to pinned releases. No recording cache or field access required."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from qvet_autonomy.world.landmark_revision import (
    AGE,
    NS,
    UNKNOWN,
    RevisionIndex,
    rebuild,
)
from scripts.worldgraph_capture import digest, encode, write_once
from scripts.worldgraph_delivery import (
    Arrival,
    Batch,
    Proof,
    files,
    publish,
    receive,
    replay,
)
from scripts.worldgraph_scene import MOVED, START, generate
from scripts.worldgraph_score import CLOCKS, initial, observe


class LandmarkRevisionTests(unittest.TestCase):
    def test_restart_receipts_and_sealed_draft(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            buyer = root / "buyer"
            exchange = root / "exchange"
            original = b""
            mission = None
            for version, clock in enumerate(CLOCKS, 1):
                inputs = (initial()[:-1], initial()[-1:], ((8, 90, (MOVED[1],)),))[
                    version - 1
                ]
                entries = []
                for rig, t, points in inputs:
                    path = root / f"s{rig}.mcap"
                    generate(path, f"rig{rig}", t, points, 17)
                    entries.append(
                        Arrival(
                            session=path.stem, rig=f"rig{rig}", received_ns=clock - NS
                        )
                    )
                batch = Batch(
                    published_ns=clock,
                    arrivals=tuple(entries),
                    directed="s8" if version == 3 else None,
                    mission_id=mission,
                )
                write_once(root / f"batch{version}.json", encode(batch.model_dump()))
                if version == 2:
                    publish(root, version, interrupt=True)
                publish(root, version)
                raw = files(exchange, version)[2].read_bytes()
                receive(exchange, buyer, version, digest(raw))
                report = json.loads((buyer / f"R{version}.json").read_bytes())
                if version == 1:
                    original = (buyer / "R1.json").read_bytes()
                    self.assertEqual(len(report["answers"]), 4)
                    self.assertEqual(report["resolved"], 1)
                elif version == 2:
                    self.assertEqual(len(report["recomputed"]), 2)
                    revisions = report["difference"]
                    self.assertEqual(sum(row["age_only"] for row in revisions), 1)
                    changed = next(row for row in revisions if not row["age_only"])
                    self.assertEqual(changed["published"], UNKNOWN)
                    self.assertEqual(changed["reassessed"], "supported_change")
                    self.assertEqual(report["mission"]["status"], "DRAFT")
                    self.assertGreaterEqual(len(report["offers"]), 2)
                    mission = report["mission"]["mission_id"]
                    # Even a fresh digest fails if a sidecar claims another result.
                    proof = Proof.model_validate_json(raw)
                    altered = proof.model_copy(update={"answers": {}})
                    tampered = encode(altered.model_dump())
                    files(exchange, version)[2].write_bytes(tampered)
                    with self.assertRaisesRegex(ValueError, "diverged"):
                        receive(exchange, buyer, 2, digest(tampered))
                    files(exchange, version)[2].write_bytes(raw)
                else:
                    self.assertEqual(report["resolution_delta"], 1)
                    self.assertEqual(report["mission_id"], mission)
                    self.assertEqual(len(report["recomputed"]), 1)
                    with self.assertRaisesRegex(ValueError, "proof digest"):
                        receive(exchange, buyer, 3, "0" * 64)
                self.assertEqual(original, (buyer / "R1.json").read_bytes())
            self.assertEqual(
                encode(replay(buyer, 1, digest(files(buyer, 1)[2].read_bytes()))),
                original,
            )

    def test_clock_boundary_order_cross_cell_alias_and_shared_echo(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            visits = tuple(
                observe(root, f"s{i}", f"rig{i}", t, t + 1, points, 17)
                for i, t, points in initial()
            )
            base = visits[0]
            a, b, c, d = sorted(base.echoes, key=lambda e: e.xy)
            self.assertEqual(base.cell(a), base.cell(b))
            self.assertNotEqual(base.cell(c), visits[3].cell(visits[3].echoes[0]))
            index = RevisionIndex(base)
            first = index.update(visits[1:-1], CLOCKS[0])
            self.assertEqual(
                first, rebuild(base, tuple(reversed(visits[1:-1])), CLOCKS[0], {})
            )
            self.assertEqual(len(first[c.feature].links), 1)
            expiry = visits[1].echoes[0].last_ns + AGE + 1
            self.assertEqual(index.update((), expiry - 1), first)
            expired = index.update((), expiry)
            self.assertEqual(index.recomputed, (d.feature,))
            self.assertEqual(expired[d.feature].supersedes, first[d.feature].event)
            index.update(visits[-1:], CLOCKS[1])
            self.assertEqual(len(index.answers[a.feature].links), 2)
            index.update(visits[-1:], CLOCKS[1])
            self.assertEqual(index.recomputed, ())
            alias = observe(root, "other", "rig6", 48, 80, (MOVED[0],), 17)
            self.assertNotEqual(alias.mcap, visits[-1].mcap)
            self.assertEqual(alias.acquisition, visits[-1].acquisition)
            with self.assertRaisesRegex(ValueError, "acquisition replay"):
                index.update((alias,), CLOCKS[1])
            echo = observe(root, "next", "rig8", 90, 93, ((-0.7, 9.0),), 17)
            with self.assertRaisesRegex(ValueError, "invalid frame"):
                index.update((echo,), START + 92 * NS)
            after = index.update((echo,), CLOCKS[2])
            self.assertEqual(set(index.recomputed), {a.feature, b.feature})
            for e in (a, b):
                self.assertEqual(after[e.feature].reason, "non_unique_correspondence")
            self.assertIs(after[c.feature], first[c.feature])
