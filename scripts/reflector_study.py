"""Score the frozen development and independent synthetic scene blocks."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Literal

from scripts.reflector_benchmark import CASES, SEEDS, Scene, shifted, trial

HELD = (541, 607, 701, 809, 907, 1009, 1103, 1201)
FAMILIES = {
    **CASES,
    "weak": ("present", Scene(visible_frames=5)),
    "extrinsic": ("present", Scene(lever_bound_m=0.08)),
    "six_cm": ("present", Scene(shifted(0.06))),
    "inside": ("present", Scene(shifted(0.29))),
    "outside": ("absent", Scene(shifted(0.31), bias=-0.03)),
    "clear": ("absent", Scene(shifted(0.85))),
}
Row = dict[str, object]
Label = Literal["original", "geometry", "identity"]
RANK = {"nearest": "nearest_m", "array": "upper_m", "paired": "paired_upper_m"}


def labels(name: str) -> dict[str, str]:
    original = FAMILIES[name][0]
    return {
        "original": original,
        "geometry": "present" if name == "swap" else original,
        "identity": original,
    }


def _cause(row: Row, method: str) -> str:
    if method == "identity":
        return "no independent continuity evidence"
    if row[method] == "confirmed":
        return "quota"
    if method == "nearest" and row["nearest_m"] is not None:
        return "no eligible anchor within tolerance"
    return str(row["paired_reason" if method == "paired" else "reason"])


def metrics(rows: list[Row], task: Label, method: str, calls: set[int]) -> Row:
    truth = [labels(str(row["case"]))[task] for row in rows]
    positives = {i for i, t in enumerate(truth) if t == "present"}
    negatives = {i for i, t in enumerate(truth) if t == "absent"}
    correct = len(calls & positives)
    false = len(calls & negatives)
    return {
        "correct": correct,
        "false": false,
        "invalid_calls": len(calls - positives - negatives),
        "missed": len(positives - calls),
        "abstained": len(rows) - len(calls),
        "precision": [correct, len(calls)],
        "recall": [correct, len(positives)],
        "false_rate": [false, len(negatives)],
        "coverage": [len(calls), len(rows)],
        "abstentions": dict(
            Counter(_cause(row, method) for i, row in enumerate(rows) if i not in calls)
        ),
    }


def summarize(rows: list[Row]) -> Row:
    ranked = {
        method: sorted(
            (i for i, row in enumerate(rows) if row[method] == "confirmed"),
            key=lambda i: (float(str(rows[i][key])), str(rows[i]["survey_sha256"])),
        )
        for method, key in RANK.items()
    }
    common = min(map(len, ranked.values()))
    if common == 0:
        raise ValueError("no common positive coverage")
    reports: Row = {}
    for method, indices in ranked.items():
        selected = set(indices[:common])
        for i, row in enumerate(rows):
            row["matched_" + method] = i in selected
        reports[method] = {
            "original": metrics(rows, "original", method, set(indices)),
            "geometry": metrics(rows, "geometry", method, set(indices)),
            "matched_geometry": metrics(rows, "geometry", method, selected),
            "matched_original": metrics(rows, "original", method, selected),
        }
    # A whole block shares one historical capture. Do not treat the rows as IID.
    blocks = []
    for seed in sorted({int(str(row["seed"])) for row in rows}):
        block = [r for r in rows if r["seed"] == seed]
        blocks.append(
            {
                "seed": seed,
                **{
                    method: metrics(
                        block,
                        "geometry",
                        method,
                        {i for i, r in enumerate(block) if r[method] == "confirmed"},
                    )
                    for method in RANK
                },
            }
        )
    identity = set()
    for i, row in enumerate(rows):
        result = row["identity"]
        if not isinstance(result, dict):
            raise TypeError("missing identity decision")
        if result["result"] == "confirmed":
            identity.add(i)
    return {
        "n": len(rows),
        "matched": common,
        "methods": reports,
        "identity": metrics(rows, "identity", "identity", identity),
        "blocks": blocks,
    }


def run(root: Path, *, held: bool) -> None:
    root.mkdir()
    rows: list[Row] = []
    for seed in HELD if held else SEEDS:
        for visit, (name, (_, scene)) in enumerate(
            (FAMILIES if held else CASES).items()
        ):
            folder = f"pass-{len(rows):03d}"
            decision = trial(root / folder, scene, seed, visit)
            rows.append(
                {
                    "seed": seed,
                    "folder": folder,
                    "case": name,
                    "truth": labels(name),
                    **decision,
                }
            )
    summary = summarize(rows)
    (root / "scores.json").write_text(
        json.dumps({**summary, "rows": rows}, indent=2), encoding="utf-8"
    )
    print(root.name, json.dumps({k: v for k, v in summary.items() if k != "blocks"}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="new directory for local synthetic evidence"
    )
    args = parser.parse_args()
    args.output.mkdir()
    run(args.output / "development", held=False)
    run(args.output / "held", held=True)


if __name__ == "__main__":
    main()
