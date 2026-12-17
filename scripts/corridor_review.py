"""Stage or recheck a complete two-version corridor review."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from fractions import Fraction
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import h3  # type: ignore[import-untyped]

from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.contracts import MAX_CORRIDOR_ARTIFACT_BYTES
from qvet_autonomy.contracts._base import JsonValue
from scripts import autonomy_release, verify_capture_value
from scripts.corridor_consumer import PinnedRelease, evidence_bytes, inspect_landmarks

RECEIPT = "local-validator-evidence.json"
SHARED = (RECEIPT, "corridor-manifest.json", "corridor.geojson")
EXPORTS = (
    *SHARED,
    "signed-capture-evidence.json",
    "capture-refresh-value.json",
    "corridor-refresh-manifest.json",
    "corridor-refresh.geojson",
    "corridor-comparison.json",
)
REPORT = "REVIEW.txt"


def _require_complete(result: dict[str, JsonValue]) -> None:
    # The general verifier also accepts a single capture without a purchase.
    if (
        result.get("settlement") != "archived_local_receipt_linked"
        or result.get("dataset") != "commitment_only"
        or result.get("refresh_dataset") != "commitment_only"
    ):
        raise ValueError("Expected a linked local receipt and both dataset commitments")
    for prefix in ("", "refresh_"):
        key = prefix + "corridor_artifact_sha256"
        digest = result.get(key)
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Missing or invalid verified {key}")
    for kind in ("fresh", "stale"):
        for when in ("before", "after"):
            key = f"{kind}_landmarks_{when}"
            count = result.get(key)
            if type(count) is not int or count < 0:
                raise ValueError(f"Missing or invalid computed {key}")


def _report(root: Path, source_sha: str) -> str:
    (archive,) = root.glob("*.zip")
    evidence = root / "evidence"
    if {p.name for p in evidence.iterdir()} != set(EXPORTS):
        raise ValueError("Expected exactly the eight legacy corridor exports")
    autonomy_release.verify(archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if (root / (archive.name + ".sha256")).read_bytes() != (
        f"{digest}  {archive.name}\n".encode("ascii")
    ):
        raise ValueError("Candidate ZIP checksum mismatch")
    with ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read(autonomy_release.MANIFEST))
        if (
            not re.fullmatch("[0-9a-f]{40}", source_sha)
            or manifest["source"]["head"] != source_sha
            or manifest["profile"] != "local_candidate"
        ):
            raise ValueError("Expected a candidate from the selected commit")
        for name in SHARED:
            if bundle.read(name) != (evidence / name).read_bytes():
                raise ValueError(f"ZIP and evidence differ for {name}")

    checked = verify_capture_value.verify(evidence, public_key=None, dataset=None)
    _require_complete(checked)
    receipt = json.loads((evidence / RECEIPT).read_bytes())
    query = json.loads((evidence / "corridor-comparison.json").read_bytes())
    cutoff = int(query["as_of_ns"]) - int(query["max_age_ns"])
    return f"""Corridor refresh | Source commit {source_sha}

The two purchases delivered these corridor versions under evidence/.
Version   GeoJSON                       Fresh   Stale   (landmark points)
Before    corridor.geojson              {checked["fresh_landmarks_before"]:>5}   {checked["stale_landmarks_before"]:>5}
After     corridor-refresh.geojson      {checked["fresh_landmarks_after"]:>5}   {checked["stale_landmarks_after"]:>5}

Both versions use WGS84 bounds [west, south, east, north] {query["bounds"]}.
As of {query["as_of_ns"]} ns, maximum age {query["max_age_ns"]} ns.
Fresh observations start at {cutoff} ns inclusive.

Verified GeoJSON SHA-256
Before  {checked["corridor_artifact_sha256"]}
After   {checked["refresh_corridor_artifact_sha256"]}

Archived local-validator receipts
Before contributor claim  {receipt["claim_address"]}
Reward transaction        {receipt["transaction_signature"]}
Buyer sale                {receipt["corridor_sale_signature"]}

After contributor claim   {receipt["refresh_claim_address"]}
Reward transaction        {receipt["refresh_transaction_signature"]}
Buyer sale                {receipt["refresh_corridor_sale_signature"]}

The harness observed execution and balances with an ephemeral six-decimal
SPL mint. The comparison measures the age of synthetic observations.
Offline checks link both deliveries to signed captures and recompute freshness.
The archive supplies the device public key and only the dataset commitments
(commitment_only for both). Offline checks do not prove execution or balances.
The ZIP's browser replay MCAP is separate from the signed settlement captures.
"""


def _copy(source: Path, destination: Path) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Expected regular file {source.name}")
    shutil.copyfile(source, destination / source.name)


def stage(root: Path, archive: Path, evidence: Path, source_sha: str) -> str:
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Stage outside the checkout")
    root.mkdir()
    (root / "evidence").mkdir()
    _copy(archive, root)
    _copy(archive.with_name(archive.name + ".sha256"), root)
    for name in EXPORTS:
        _copy(evidence / name, root / "evidence")
    report = _report(root, source_sha)
    (root / REPORT).write_text(report, encoding="utf-8", newline="\n")
    return report


def verify(root: Path, source_sha: str) -> str:
    report = _report(root, source_sha)
    if (root / REPORT).read_bytes() != report.encode():
        raise ValueError("Review report differs from verified evidence")
    return report


def _checkout(evidence: Path) -> tuple[dict[str, JsonValue], dict[str, JsonValue], int]:
    receipt = json.loads(evidence_bytes(evidence / RECEIPT))
    manifest = json.loads(evidence_bytes(evidence / "corridor-refresh-manifest.json"))
    price = verify_capture_value.verify_sponsored_sale(receipt, manifest)
    if (
        receipt["sponsored_checkout_recovery"]
        != "accepted-response-lost-process-killed-two-retries"
        or receipt["sponsored_checkout_restore"]
        != "retained-intent-finalized;missing-intent-no-access"
        or receipt["contributor_recovery"]
        != "validator-accepted-response-lost-journal-reopened"
        or receipt["duplicate_claim"] != "rejected"
        or "admission" in receipt
    ):
        raise ValueError("expected legacy contribution and checkout recovery evidence")
    return receipt, manifest, price


def _cell_list(cells: set[str]) -> str:
    return ", ".join(sorted(cells)) or "none"


_PaidWindows = dict[tuple[str, int, str], list[tuple[int, int]]]


def _paid_windows(
    manifest: dict[str, JsonValue], requested: set[str], *proofs: dict[str, JsonValue]
) -> _PaidWindows:
    """Match verified rewards to release tiles. The refreshed tile also includes an unpaid repeat."""
    tiles, provenance = manifest["tiles"], manifest["capture_provenance"]
    if not isinstance(tiles, list) or not isinstance(provenance, dict):
        raise TypeError("missing release lineage")
    support: _PaidWindows = {}
    for proof in proofs:
        capture = SignedCapture.model_validate(proof["signed_capture"]).manifest
        session = capture.session_id
        chunks = {chunk.chunk_id for chunk in capture.chunks}
        value = proof["value"]
        if not isinstance(value, dict) or not isinstance(value["cells"], list):
            raise TypeError("invalid reward coverage")
        source = provenance[session]
        if (
            not isinstance(source, dict)
            or source["data_sha256"] != value["dataset_sha256"]
            or source["capture_manifest_sha256"] != value["capture_manifest_sha256"]
        ):
            raise ValueError("release and reward reference different captures")
        window = (int(capture.observation_from_ns), int(capture.observation_to_ns))
        linked = False
        for tile in tiles:
            if not isinstance(tile, dict):
                raise TypeError("invalid release tile")
            tile_id, version = tile["tile_id"], tile["version"]
            sessions, inputs = tile["input_session_ids"], tile["input_chunk_ids"]
            if (
                not isinstance(tile_id, str)
                or type(version) is not int
                or not isinstance(sessions, list)
                or not isinstance(inputs, list)
            ):
                raise TypeError("invalid tile lineage")
            if session in sessions and chunks.issubset(inputs):
                linked = True
                for row in value["cells"]:
                    if (
                        not isinstance(row, dict)
                        or str(row["h3_cell"]) not in requested
                    ):
                        raise ValueError("paid cell outside requested mission")
                    support.setdefault(
                        (tile_id, version, str(row["h3_cell"])), []
                    ).append(window)
        if not linked:
            raise ValueError("release lacks a paid session and its input chunks")
    return support


def _qualifying_cells(
    release: PinnedRelease,
    release_id: str,
    support: _PaidWindows,
    resolution: int,
    instant: int,
    age_ns: int,
) -> set[str]:
    qualifying: set[str] = set()

    def count_point(lon: float, lat: float, properties: dict[str, object]) -> None:
        cell = str(h3.latlng_to_cell(lat, lon, resolution))
        tile_id, version = properties["tile_id"], properties["tile_version"]
        if not isinstance(tile_id, str) or type(version) is not int:
            raise TypeError("invalid delivered tile reference")
        seen = int(str(properties["last_seen_ns"]))
        windows = support.get((tile_id, version, cell), ())
        if any(start <= seen <= end for start, end in windows):
            qualifying.add(cell)

    # The requested H3 cells define the extent. The comparison box only
    # describes the archived point-count demonstration.
    inspect_landmarks(
        release.manifest,
        release.artifact,
        release_id,
        release.version,
        (-180, -90, 180, 90),
        as_of_ns=instant,
        max_age_ns=age_ns,
        on_fresh_point=count_point,
    )
    return qualifying


def _coverage_line(requested: set[str], qualifying: set[str], spend: int) -> str:
    cost = str(Fraction(spend, len(qualifying))) if qualifying else "undefined"
    return (
        f"v2 coverage {len(qualifying)}/{len(requested)} | Qualifying {_cell_list(qualifying)}"
        f" | Unmet {_cell_list(requested - qualifying)} | Cost per qualifying cell (atomic) {cost}"
    )


def mission_cost(
    root: Path,
    source_sha: str,
    cells: list[str],
    max_age_seconds: int,
    evaluations: list[int],
) -> str:
    """Evaluate one complete mission against the purchased v2, keeping payouts fixed."""
    verify(root, source_sha)
    evidence = root / "evidence"
    receipt, manifest, price = _checkout(evidence)
    first = json.loads(evidence_bytes(evidence / "signed-capture-evidence.json"))
    refresh = json.loads(evidence_bytes(evidence / "capture-refresh-value.json"))
    demand = first["demand"]
    requested = set(cells)
    targets = [row["h3_cell"] for row in demand["cells"]]
    if (
        not requested
        or any(not h3.is_valid_cell(cell) for cell in requested)
        or len({h3.get_resolution(cell) for cell in requested}) != 1
        or sorted(targets) != sorted(requested)
        or demand["basis"] != "finalized_contributions"
        or demand["mission_id"] != first["quote"]["mission_id"]
        or len(requested) != first["value"]["target_cell_count"]
        or not evaluations
        or type(max_age_seconds) is not int
        or max_age_seconds <= 0
    ):
        raise ValueError(
            "expected the complete mission target set and a positive age limit"
        )
    resolution = h3.get_resolution(targets[0])
    prior = json.loads(evidence_bytes(evidence / "corridor-manifest.json"))
    release_id = str(prior["release_id"])
    before = PinnedRelease(
        1,
        prior,
        evidence_bytes(evidence / "corridor.geojson", MAX_CORRIDOR_ARTIFACT_BYTES),
    )
    after = PinnedRelease(
        2,
        manifest,
        evidence_bytes(
            evidence / "corridor-refresh.geojson", MAX_CORRIDOR_ARTIFACT_BYTES
        ),
    )
    baseline = _paid_windows(prior, requested, first)
    refreshed = _paid_windows(manifest, requested, first, refresh)
    initial_fee = int(str(receipt["treasury_fee_atomic"]))
    refresh_fee = int(str(receipt["refresh_treasury_fee_atomic"]))
    initial = int(str(receipt["contributor_payout_atomic"])) + initial_fee
    revisit = int(str(receipt["refresh_contributor_payout_atomic"])) + refresh_fee
    spend = initial + revisit
    fees = initial_fee + refresh_fee
    lines = [
        "Synthetic local-validator fixture | Six-decimal test tokens | Hypothetical buyer terms",
        f"Mission {demand['mission_id']} | Campaign {receipt['campaign_id']} | Requested {_cell_list(requested)}",
        f"{release_id} v2 | {len(after.artifact)} bytes | SHA-256 {manifest['artifact_sha256']}",
        f"Sponsor spend {spend} atomic = {initial} initial + {revisit} refresh (finalized in local harness)",
        f"Includes {spend - fees} to contributor and {fees} to treasury",
        f"Separate v2 checkout {price} atomic to merchant | Fee payer spent {receipt['refresh_corridor_sponsor_fee_lamports']} test lamports",
        "Harness recorded one debit across retries with the same receipt and bytes",
        f"Maximum landmark age {max_age_seconds} seconds inclusive | Physical accuracy unknown",
        "No receipt ties delivery to a time. Each scenario uses the supplied time.",
    ]
    age_ns = max_age_seconds * 1_000_000_000
    for instant in evaluations:
        if instant < int(str(manifest["published_at_ns"])):
            raise ValueError("evaluation precedes release publication")
        previous = _qualifying_cells(
            before, release_id, baseline, resolution, instant, age_ns
        )
        qualifying = _qualifying_cells(
            after, release_id, refreshed, resolution, instant, age_ns
        )
        lines.append(f"As of {instant} ns | Cutoff {instant - age_ns} ns")
        lines.append(
            f"v1 coverage {len(previous)}/{len(requested)} | "
            + _coverage_line(requested, qualifying, spend)
        )
    return "\n".join(lines)


def walkthrough(root: Path, source_sha: str, protected: Path | None) -> str:
    """Keep the purchased versions, the registry run and geometry controls separate."""
    from scripts.reflector_benchmark import CASES, trial

    report = verify(root, source_sha)
    receipt, manifest, price = _checkout(root / "evidence")
    lines = [
        f"Legacy local validator | A sponsor funded {receipt['campaign_id']} for stale landmark points.",
        f"Signed fixture | A contributor supplied {receipt['refresh_session_id']}. The worker published a new WorldGraph corridor version. Sensor data stayed off-chain.",
        (
            f"Escrow {receipt['campaign_budget_atomic']} atomic units. The contributor received "
            f"{receipt['refresh_contributor_payout_atomic']} for the refresh. "
            f"Treasury fee {receipt['refresh_treasury_fee_atomic']}."
        ),
        f"Solana rejected a duplicate claim. The journal recovered the lost payout response. Remaining escrow {receipt['final_remaining_budget_atomic']}.",
        f"Delivery | Verified {manifest['release_id']} v{manifest['version']} bytes against the archived digest.",
        (
            f"The harness recorded one {price}-unit buyer debit after response loss. "
            "Retries returned the same artifact and receipt."
        ),
        (
            "Offline checks verify archived arithmetic and signatures on the capture manifests. "
            "Only the harness checked entitlement and finalized execution."
        ),
        "No reflector survey links to this purchase. Geometry and individual identity remain unresolved.",
        "Test tokens only. The buyer still needs to set an acceptable error rate and refresh price.",
        report,
    ]
    if protected is not None:
        proof = verify_capture_value.verify(protected, public_key=None, dataset=None)
        if (
            proof.get("device_intent") != "signed_transaction_bound"
            or proof.get("fixture_coverage") != "bound_to_mission_and_capture"
            or proof.get("settlement") != "archived_local_receipt_linked"
            or proof.get("dataset") != "commitment_only"
            or not proof.get("corridor_artifact_sha256")
            or not proof.get("corridor_purchase_atomic")
        ):
            raise ValueError(
                "expected separate protected coverage and delivery evidence"
            )
        lines.append(
            "Separate protected validator | Device admission binds the signed transaction "
            f"to quote {proof['reward_quote_id']}. Dataset commitment_only. "
            f"Single purchase {proof['corridor_purchase_atomic']} units. Delivery SHA-256 {proof['corridor_artifact_sha256']}."
        )
    lines.append(
        "Separate synthetic NORMAL controls | Unsigned simulations. No purchase or reward."
    )
    with tempfile.TemporaryDirectory() as temp:
        for name in ("true", "occluded", "swap"):
            row = trial(Path(temp) / name, CASES[name][1], 103, list(CASES).index(name))
            identity = row["identity"]
            if not isinstance(identity, dict):
                raise TypeError("missing identity decision")
            lines.append(
                f"{name} | Geometry {row['array']} ({row['reason']}). "
                f"Identity {identity['result']} ({identity['reason']}). Survey {row['survey_sha256']}."
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    writer = commands.add_parser("stage")
    writer.add_argument("--archive", type=Path, required=True)
    writer.add_argument("--evidence-dir", type=Path, required=True)
    reader = commands.add_parser("walkthrough")
    reader.add_argument(
        "--protected", type=Path, help="separate protected useful-coverage export"
    )
    cost = commands.add_parser(
        "cost", help="evaluate mission spend against purchased v2 cells"
    )
    cost.add_argument(
        "--cell",
        action="append",
        required=True,
        help="repeat for each requested H3 cell",
    )
    cost.add_argument("--max-age-seconds", type=int, required=True)
    cost.add_argument("--as-of-ns", type=int, action="append", required=True)
    for command in (writer, commands.add_parser("verify"), reader, cost):
        command.add_argument("directory", type=Path)
        command.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    try:
        if args.command == "stage":
            print(
                stage(args.directory, args.archive, args.evidence_dir, args.source_sha)
            )
        elif args.command == "cost":
            print(
                mission_cost(
                    args.directory,
                    args.source_sha,
                    args.cell,
                    args.max_age_seconds,
                    args.as_of_ns,
                )
            )
        elif args.command == "walkthrough":
            print(walkthrough(args.directory, args.source_sha, args.protected))
        else:
            print(verify(args.directory, args.source_sha))
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
