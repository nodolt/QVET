"""Check local pilot accounting without exporting any payment payloads."""

import argparse
import json
from pathlib import Path

from scripts.release_checks import require


def verify(root: Path) -> None:
    for path in ("purchase.json", "recovery/results.json"):
        require(
            (root / path).is_file(),
            f"Missing {path}. Check the legacy purchase step and its .tmp rehearsal path.",
        )
    sale = json.loads((root / "purchase.json").read_bytes())
    restore = json.loads((root / "recovery/results.json").read_bytes())
    worker = sale["recovery"]
    require(
        restore["recovery_counts"]
        == {
            "acknowledged": 7,
            "covered": 6,
            "replayed": 1,
            "duplicates": 0,
            "quarantined": 0,
            "missing": 0,
        }
        and restore["missing_control"]["missing"] == 1
        and restore["wrong_device_control"]["quarantined"] == 1
        and restore["pre_cut_chunks_restored"] == 1
        and restore["mismatched_component"] == "rejected"
        and restore["repaired_tile_version"] == 8
        and restore["other_tenant"] == 404,
        "Recovery accounting or refusal mismatch",
    )
    require(
        worker["worker_offline"]["pending"] == 1
        and worker["worker_restarted"]["pending"] == 0
        and worker["worker_restarted"]["unique"] == 7
        and worker["worker_restarted"]["attempts"] == 8
        and sorted(worker["published"].values()) == list(range(1, 8))
        and worker["replays"] == 2
        and worker["stale_history"] == "held for review"
        and worker["protected_checkout_hold"]
        and all(
            worker["receipt_first"][k] == worker["receipt_retry"][k]
            for k in ("receipt", "manifest")
        ),
        "Restart, republication or retention mismatch",
    )
    versions = sale["versions"]
    require(
        set(sale["paid_denied"]) == {"live", "device", "replacement"}
        and sale["redelivery"]
        and sale["missing"] == sale["other_tenant"] == sale["cross_version"] == 404
        and [v["version"] for v in versions] == [1, 2]
        and len({v["receipt"] for v in versions}) == 2
        and len({v["artifact"] for v in versions}) == 2
        and int(sale["buyer_delta_atomic"]) == -20000
        and int(sale["merchant_delta_atomic"]) == 20000
        and int(sale["buyer_before"]) - int(sale["buyer_after"])
        == int(sale["merchant_after"]) - int(sale["merchant_before"])
        == sum(int(v["price_atomic"]) for v in versions)
        == 20000,
        "Entitlement, isolation or debit mismatch",
    )
    for row in versions:
        first, lost = row["first"], row["lost_final"]
        require(
            (row["offer"], row["submitted"], row["retry_after"]) == (402, 202, "1")
            and int(row["price_atomic"]) == 10000
            and first == row["retry"] == row["restore"] == row["restore_retry"]
            and first["body"] == row["artifact"]
            and first["receipt"] == lost["receipt"] == row["receipt"]
            and first["status"] == lost["status"] == 200
            and first["etag"] == lost["etag"],
            "Charged delivery changed across retry or restore",
        )
    print(
        "7 publications, 6 covered, 1 replayed, 0 duplicates, 2 purchases, 20000 atomic"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
