"""Rebuild and verify the deterministic browser replay without credentials."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from solders.pubkey import Pubkey

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.demo.bundle import build_demo_bundle, write_demo_bundle
from qvet_autonomy.replay.fixture import generate_deterministic_fixture

DEFAULT_BUNDLE = Path("public/autonomy/demo-bundle.json")
PROGRAM = Pubkey.from_string("E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR")


def _object(value: JsonValue) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError("Invalid demo proof object")
    return value


def proof_manifest(
    bundle: dict[str, JsonValue], sponsor: Pubkey | None = None
) -> dict[str, JsonValue]:
    session = _object(bundle["session_metadata"])
    reward = _object(bundle["mission_and_reward"])
    mission, quote = _object(reward["mission"]), _object(reward["reward_quote"])
    proof: dict[str, JsonValue] = {
        "schema": "qvet.autonomy_demo_proof/1",
        "mode": "deterministic_browser_fixture",
        "bundle_payload_sha256": bundle["bundle_payload_sha256"],
        "capture_sha256": session["mcap_sha256"],
        "session_id": session["session_id"],
        "observation_chunk_ids": session["observation_chunk_ids"],
        "campaign_id": mission["campaign_id"],
        "campaign_budget_atomic": mission["budget_atomic"],
        "quote_id": quote["reward_quote_id"],
        "quote_created_at_ns": str(quote["created_at_ns"]),
        "quote_expires_at_ns": str(quote["expires_at_ns"]),
        "amounts": reward["fee_breakdown"],
        "program": str(PROGRAM),
    }
    if sponsor is not None:
        campaign, _ = Pubkey.find_program_address(
            [b"campaign", bytes(sponsor), str(proof["campaign_id"]).encode()], PROGRAM
        )
        claim, _ = Pubkey.find_program_address(
            [b"claim", bytes(campaign), str(proof["quote_id"]).encode()], PROGRAM
        )
        proof.update(
            {
                "sponsor": str(sponsor),
                "campaign_address": str(campaign),
                "claim_address": str(claim),
            }
        )
    return proof


def rebuild_bundle() -> dict[str, JsonValue]:
    with tempfile.TemporaryDirectory(prefix="qvet-demo-replay-") as directory:
        capture = Path(directory) / "fixture.mcap"
        generate_deterministic_fixture(capture)
        return build_demo_bundle(capture)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument(
        "--write", action="store_true", help="Regenerate the selected browser artifact"
    )
    parser.add_argument(
        "--sponsor",
        type=Pubkey.from_string,
        help="Derive addresses for this public key",
    )
    args = parser.parse_args()
    current = rebuild_bundle()
    if args.write:
        write_demo_bundle(current, args.bundle)
    else:
        observed = json.loads(args.bundle.read_text(encoding="utf-8"))
        if canonical_json(observed) != canonical_json(current):
            parser.error("browser bundle differs from the canonical replay")
    print(json.dumps(proof_manifest(current, args.sponsor), sort_keys=True))


if __name__ == "__main__":
    main()
