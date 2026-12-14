"""Stage or recheck a complete two-version corridor review."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from qvet_autonomy.contracts._base import JsonValue
from scripts import autonomy_release, verify_capture_value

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


def walkthrough(root: Path, source_sha: str, protected: Path | None) -> str:
    """Keep the purchased versions, the registry run and geometry controls separate."""
    from scripts.reflector_benchmark import CASES, trial

    report = verify(root, source_sha)
    evidence = root / "evidence"
    receipt = json.loads((evidence / RECEIPT).read_bytes())
    manifest = json.loads((evidence / "corridor-refresh-manifest.json").read_bytes())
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
    for command in (writer, commands.add_parser("verify"), reader):
        command.add_argument("directory", type=Path)
        command.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    try:
        if args.command == "stage":
            print(
                stage(args.directory, args.archive, args.evidence_dir, args.source_sha)
            )
        elif args.command == "walkthrough":
            print(walkthrough(args.directory, args.source_sha, args.protected))
        else:
            print(verify(args.directory, args.source_sha))
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
