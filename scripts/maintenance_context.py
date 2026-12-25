"""Validated local maintenance registry shared by the context CLI and MCP."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NotRequired, TypedDict, cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from referencing import Registry
from referencing.exceptions import Unresolvable

REGISTRY = "docs/autonomy/maintenance-contracts.json"
SCHEMA = "schemas/autonomy/qvet.maintenance_registry.v1.json"
_LIMIT = 1_048_576
_PART = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*\Z")
_SOURCE_PREFIXES = (
    "qvet_autonomy/",
    "qvet_demo/",
    "solana/programs/",
    "native/x402-buyer/src/",
    "lib/",
    "app/autonomy/demo/",
    "scripts/",
    ".github/workflows/",
)


class ContextError(ValueError):
    """Invalid maintenance metadata or an unknown context ID."""


class Invariant(TypedDict):
    id: str
    rule: str
    profile: str


class Fixture(TypedDict):
    path: str
    sha256: str
    evidence: str


class Subsystem(TypedDict):
    id: str
    state_owner: str
    sources: list[str]
    docs: list[str]
    skills: list[str]
    depends_on: list[str]
    schemas: list[str]
    profiles: list[str]
    inputs: NotRequired[str]
    boundaries: NotRequired[str]
    escalation: NotRequired[str]
    upstream: NotRequired[list[str]]
    invariants: NotRequired[list[Invariant]]
    fixtures: NotRequired[list[Fixture]]


@dataclass(frozen=True, slots=True)
class Profile:
    subsystem: str
    selectors: tuple[str, ...]
    timeout_seconds: int
    evidence: str
    escalation: tuple[str, ...] = ()


PROFILES = {
    "settlement-recovery": Profile(
        "settlement",
        (
            "tests.autonomy.test_settlement_reconciler.SettlementReconcilerTests.test_finalized_status_without_transaction_holds_reservation_after_restart",
            "tests.autonomy.test_settlement_reconciler.SettlementReconcilerTests.test_conflicting_finalized_payout_never_updates_accounting",
            "tests.autonomy.test_capture_rewards.CaptureRewardTests.test_one_signed_capture_cannot_reserve_two_customer_campaigns",
            "tests.autonomy.test_capture_rewards.CaptureRewardTests.test_refresh_quote_binds_prior_cell_and_capture",
            "tests.autonomy.test_corridor_review.CorridorReviewTests.test_sponsored_receipt_requires_consistent_retry_and_price",
            "tests.autonomy.test_x402_buyer.ExactSvmTests.test_recovery_pins_wire_fee_and_entitlement",
            "tests.autonomy.test_corridor_review.CorridorReviewTests.test_protected_sale_matches_one_release",
        ),
        120,
        "Temporary SQLite; fixture RPC responses; no wallet or chain writes.",
        (
            "Node 22, frozen pnpm dependencies, pinned local Agave/SBF; see .github/workflows/autonomy.yml.",
            "pnpm test:marketplace:local --evidence-dir .tmp/maintenance-legacy",
            "pnpm test:marketplace:local --x402 --evidence-dir .tmp/maintenance-x402",
            "pnpm test:marketplace:local --device-proof --useful-coverage --evidence-dir .tmp/maintenance-protected",
            "python -m scripts.solana.test_marketplace_svm <compiled-sbf-directory> --cases 1000",
        ),
    ),
    "sensor-evidence": Profile(
        "sensor-replay",
        (
            "tests.autonomy.test_corridor_change.CorridorChangeTests.test_revisit_with_stale_and_occluded_evidence_does_not_replace_prior",
            "tests.autonomy.test_corridor_change.CorridorChangeTests.test_correction_keeps_previous_record_and_requires_new_evidence",
            "tests.autonomy.test_corridor_history.CorridorHistoryTests.test_late_revision_and_revisit_against_same_time_control",
            "tests.autonomy.test_landmark_revision.LandmarkRevisionTests.test_restart_receipts_and_sealed_draft",
            "tests.autonomy.test_landmark_revision.LandmarkRevisionTests.test_clock_boundary_order_cross_cell_alias_and_shared_echo",
            "tests.autonomy.test_world_store.WorldGraphStoreTests.test_delayed_capture_preserves_newer_geometry_and_history",
            "tests.autonomy.test_corridor_change.CorridorChangeTests.test_shadow_selection_matches_exhaustive_spend_and_yield",
            "tests.autonomy.test_corridor_change.CorridorChangeTests.test_capped_selection_keeps_best_single_and_valid_fractional_bound",
            "tests.autonomy.test_corridor_releases.CorridorReleaseTests.test_private_release_pins_bytes_across_reopen_and_new_tile_version",
            "tests.test_radar_driver.RadarDriverTests.test_physical_binary_fixture_preserves_exact_ti_and_can_vectors",
            "tests.autonomy.test_capture_spool.CaptureSpoolTests.test_host_rejects_radar_after_last_trusted_pose_before_signing",
            "tests.autonomy.test_capture_spool.CaptureSpoolTests.test_lost_response_and_restart_replay_one_signed_capture",
            "tests.autonomy.test_enterprise_api.EnterpriseApiTests.test_chunk_coding_limits_before_storage",
            "tests.autonomy.test_multisensor_capture.MultisensorCaptureTests.test_selected_lidar_profile_refuses_missing_unposed_or_mismatched_data",
            "tests.autonomy.test_reflector_presence.ReflectorTests.test_replacement_matches_geometry_without_identity_or_delivery",
            "tests.autonomy.test_reflector_presence.ReflectorTests.test_paired_gain_preserves_incumbent_and_invalid_rows",
        ),
        120,
        "Synthetic fault sequence; serialized consumer evidence; no field or reward claim.",
    ),
}


def canonical(document: object) -> str:
    return (
        json.dumps(document, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        + "\n"
    )


def _read(root: Path, relative: str) -> bytes:
    parts = relative.split("/")
    if not all(
        _PART.fullmatch(part) or (index == 0 and part in {".agents", ".github"})
        for index, part in enumerate(parts)
    ):
        raise ContextError(f"Invalid maintenance reference: {relative}")
    path = root
    try:
        for part in parts:
            path /= part
            info = path.lstat()
            if (
                stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ContextError(f"Linked maintenance reference: {relative}")
        if not stat.S_ISREG(info.st_mode) or info.st_size > _LIMIT:
            raise ContextError(f"Invalid maintenance file type or size: {relative}")
        with path.open("rb") as stream:
            payload = stream.read(_LIMIT + 1)
    except OSError as error:
        raise ContextError(f"Unreadable maintenance reference: {relative}") from error
    if len(payload) > _LIMIT:
        raise ContextError(f"Maintenance reference exceeds size limit: {relative}")
    return payload


def _json(root: Path, relative: str) -> object:
    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ContextError(f"Duplicate key in {relative}")
        return result

    try:
        return json.loads(_read(root, relative), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ContextError(f"Invalid maintenance JSON: {relative}") from error


def _test_path(selector: str) -> str:
    return selector.rsplit(".", 2)[0].replace(".", "/") + ".py"


def _validate_selector(root: Path, selector: str) -> None:
    _, class_name, method = selector.rsplit(".", 2)
    try:
        tree = ast.parse(_read(root, _test_path(selector)))
    except SyntaxError as error:
        raise ContextError(f"Invalid maintenance test source: {selector}") from error
    if not any(
        isinstance(node, ast.ClassDef)
        and node.name == class_name
        and any(
            isinstance(child, ast.FunctionDef) and child.name == method
            for child in node.body
        )
        for node in tree.body
    ):
        raise ContextError(f"Missing maintenance test: {selector}")


@dataclass(frozen=True, slots=True)
class Context:
    resources: dict[str, str]

    def read(self, uri: str) -> str:
        try:
            return self.resources[uri]
        except KeyError:
            raise ContextError("Unknown context resource") from None


def load_context(root: Path) -> Context:
    schema = _json(root, SCHEMA)
    if not isinstance(schema, dict):
        raise ContextError("Invalid maintenance registry schema")
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as invalid_schema:
        raise ContextError("Invalid maintenance registry schema") from invalid_schema
    authored = _json(root, REGISTRY)
    try:
        validator = Draft202012Validator(schema, registry=Registry())
        violation = next(validator.iter_errors(authored), None)
    except Unresolvable as error:
        raise ContextError("Unresolved offline maintenance schema reference") from error
    if violation is not None:
        raise ContextError(
            f"Invalid maintenance registry at {violation.json_path} ({violation.validator})"
        )
    rows = cast(dict[str, list[Subsystem]], authored)["subsystems"]
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ContextError("Duplicate maintenance subsystem ID")

    resources: dict[str, str] = {}
    digests: dict[str, str] = {}
    catalogue: dict[str, object] = {}
    for name, profile in PROFILES.items():
        owner = by_id.get(profile.subsystem)
        if owner is None or name not in owner["profiles"]:
            raise ContextError(f"Missing profile owner: {name}")
        for selector in profile.selectors:
            _validate_selector(root, selector)
        catalogue[name] = {
            "subsystem": profile.subsystem,
            "command": f"python -m scripts.autonomy_context --verify-profile {name}",
            "selectors": profile.selectors,
            "timeout_seconds": profile.timeout_seconds,
            "evidence": profile.evidence,
            "manual_verification": profile.escalation,
        }
    for name, row in sorted(by_id.items()):
        if name in row["depends_on"] or set(row["depends_on"]) - by_id.keys():
            raise ContextError(f"Invalid dependency for maintenance subsystem: {name}")
        invariants = row.get("invariants", [])
        if len({item["id"] for item in invariants}) != len(invariants):
            raise ContextError(f"Duplicate maintenance invariant: {name}")
        if any(profile not in PROFILES for profile in row["profiles"]) or any(
            item["profile"] not in row["profiles"] for item in invariants
        ):
            raise ContextError(f"Unresolved maintenance profile: {name}")
        if any(
            not path.startswith("schemas/autonomy/") or not path.endswith(".json")
            for path in row["schemas"]
        ):
            raise ContextError(f"Invalid schema reference: {name}")
        if any(
            not path.startswith(".agents/skills/qvet-")
            or not path.endswith("/SKILL.md")
            for path in row["skills"]
        ):
            raise ContextError(f"Invalid skill reference: {name}")
        if any(
            not path.startswith(_SOURCE_PREFIXES)
            or not path.endswith((".py", ".rs", ".ts", ".tsx", ".yml"))
            for path in row["sources"]
        ):
            raise ContextError(f"Invalid source reference: {name}")
        if any(
            path != "README.md"
            and not (
                path.startswith(("docs/autonomy/", "docs/legacy/"))
                and path.endswith(".md")
            )
            for path in row["docs"]
        ):
            raise ContextError(f"Invalid documentation reference: {name}")
        tests = {
            _test_path(selector)
            for profile in row["profiles"]
            for selector in PROFILES[profile].selectors
        }
        fixtures = {
            fixture["path"]: fixture["sha256"] for fixture in row.get("fixtures", [])
        }
        if len(fixtures) != len(row.get("fixtures", [])) or any(
            not path.startswith("tests/fixtures/") for path in fixtures
        ):
            raise ContextError(f"Invalid fixture reference: {name}")
        references = (
            set(row["sources"] + row["docs"] + row["skills"] + row["schemas"])
            | tests
            | fixtures.keys()
        )
        for path in sorted(references - digests.keys()):
            digests[path] = hashlib.sha256(_read(root, path)).hexdigest()
        for path, expected in fixtures.items():
            if digests[path] != expected:
                raise ContextError(f"Maintenance fixture digest mismatch: {path}")
        fingerprints = {path: digests[path] for path in sorted(references)}
        prefix = f"qvet://subsystems/{name}"
        profiles = {profile: catalogue[profile] for profile in row["profiles"]}
        content = {
            "schema": "qvet.maintenance_contract/1",
            **row,
            "verification": profiles,
            "references_sha256": fingerprints,
        }
        digest = hashlib.sha256(canonical(content).encode()).hexdigest()
        resources[f"{prefix}/contract"] = canonical({**content, "sha256": digest})
        resources[f"{prefix}/invariants"] = canonical(
            {"subsystem": name, "invariants": invariants}
        )
        resources[f"{prefix}/schemas"] = canonical(
            {
                "subsystem": name,
                "schemas": {path: digests[path] for path in row["schemas"]},
            }
        )
    resources["qvet://subsystems"] = canonical(
        {
            "subsystems": [
                {
                    "id": name,
                    "state_owner": by_id[name]["state_owner"],
                    "contract": f"qvet://subsystems/{name}/contract",
                }
                for name in sorted(by_id)
            ]
        }
    )
    resources["qvet://verification/profiles"] = canonical(catalogue)
    if any(len(payload.encode()) > _LIMIT for payload in resources.values()):
        raise ContextError("Maintenance resource exceeds size limit")
    return Context(resources)


def verify_profile(root: Path, name: str) -> tuple[dict[str, object], int]:
    if name not in PROFILES:
        raise ContextError("Unknown verification profile")
    profile = PROFILES[name]
    keys = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
    env = {key: value for key, value in os.environ.items() if key.upper() in keys}
    try:
        result = subprocess.run(
            (sys.executable, "-B", "-m", "unittest", *profile.selectors),
            cwd=root,
            env=env,
            timeout=profile.timeout_seconds,
            check=False,
            stdout=sys.stderr,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        reason = (
            "timeout"
            if isinstance(error, subprocess.TimeoutExpired)
            else "runner-unavailable"
        )
        return {"profile": name, "state": "blocked", "reason": reason}, 2
    status = "passed" if result.returncode == 0 else "failed"
    return {"profile": name, "state": status, "test_exit": result.returncode}, int(
        result.returncode != 0
    )
