"""Offline verifier. Supply a manifest pin from an independent channel."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify(root: Path, pin: str) -> None:
    if root.is_symlink() or (root / "manifest.json").is_symlink():
        raise ValueError("unsafe root")
    raw = (root / "manifest.json").read_bytes()
    if digest(raw) != pin:
        raise ValueError("manifest pin mismatch")
    hashes = json.loads(raw)
    if (
        not isinstance(hashes, dict)
        or not {
            "results.json",
            "purchase.json",
            "events.json",
            "summary.json",
            "openapi.json",
        }
        <= hashes.keys()
    ):
        raise ValueError("incomplete evidence")
    if {p.name for p in root.iterdir()} != set(hashes) | {"manifest.json"}:
        raise ValueError("unexpected inventory")
    for name, expected in hashes.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,88}", name):
            raise ValueError("unsafe name")
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("unsafe file")
        data = path.read_bytes()
        if digest(data) != expected:
            raise ValueError("modified component")
        if re.search(
            rb"(?i)bearer [A-Za-z0-9._-]{12,}|BEGIN [A-Z ]*PRIVATE KEY|SENTINEL123|[A-Z]:[\\/]+Users",
            data,
        ):
            raise ValueError("private marker")
    result = json.loads((root / "results.json").read_bytes())
    counts = result["recovery_counts"]
    if (
        counts["acknowledged"] != counts["covered"] + counts["replayed"]
        or any(counts[k] for k in ("duplicates", "quarantined", "missing"))
        or result["post_cut_manual"]
        or result["missing_control"]["missing"] != 1
    ):
        raise ValueError("unbalanced recovery")
    sale = json.loads((root / "purchase.json").read_bytes())
    if (
        [r["version"] for r in sale["versions"]] != [1, 2]
        or not sale["redelivery"]
        or sale["cross_version"] != 404
        or int(sale["merchant_delta_atomic"]) != -int(sale["buyer_delta_atomic"])
        or sum(r["price_atomic"] for r in sale["versions"])
        != int(sale["merchant_delta_atomic"])
    ):
        raise ValueError("unbalanced purchase")
    for key in ("artifact", "receipt"):
        if (
            len(
                {
                    row[key]
                    for row in sale["versions"]
                    if re.fullmatch("[a-f0-9]{64}", row[key])
                }
            )
            != 2
        ):
            raise ValueError("missing identifier")
    alerts = json.loads((root / "events.json").read_bytes())["events"]
    for kind in ("worker_stall", "integrity_failure"):
        if [a["status"] for a in alerts if a["category"] == kind] != [
            "firing",
            "resolved",
        ]:
            raise ValueError("unclosed incident")
    rows = json.loads((root / "summary.json").read_bytes())
    if not {"quiet", "pilot", "burst", "stalled"} <= {r["case"] for r in rows}:
        raise ValueError("missing workload")
    for row in rows:
        events = json.loads((root / (row["case"] + "-raw.json")).read_bytes())["events"]
        releases = [e for e in events if e["type"] == "release"]
        times = {e["index"]: e["due"] for e in events if e["type"] == "upload"}
        measurements = sorted(1000 * (e["done"] - times[e["index"]]) for e in releases)
        if (
            not measurements
            or row["published"] != len(measurements)
            or len(times) != row["offered"]
            or not row["history_verified"]
            or not math.isclose(
                row["publication_ms_p95"],
                measurements[math.ceil(len(measurements) * 0.95) - 1],
            )
            or row["read_ok"]
            != sum(e["type"] == "read" and e["status"] == 200 for e in events)
        ):
            raise ValueError("inconsistent metrics")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("pin")
    args = parser.parse_args()
    verify(args.folder, args.pin)
    print(
        "Verified evidence inventory, recovery, payments, alerts and workload totals."
    )


if __name__ == "__main__":
    main()
