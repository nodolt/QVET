"""Generate and check QVET Autonomy's source-derived engineering index."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.device_proof import CaptureManifest, SignedCapture
from qvet_autonomy.collection.health import HEALTH_POLICY
from qvet_autonomy.collection.planner import COLLECTION_POLICY
from qvet_autonomy.rewards.capture_value import POLICY

_GUIDES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".cursor/rules/backend-safety.mdc",
    "docs/autonomy/ENTERPRISE_API.md",
    "docs/autonomy/RELEASE.md",
    "docs/autonomy/INTELLIGENCE.md",
)
_LINK = re.compile(r"\[[^\]\n]+\]\(([^)\s]+)\)")
_MODULE = re.compile(
    r"(?:python(?:\.exe)?|python3)\s+-m\s+((?:qvet_autonomy|scripts|tests)(?:\.[a-zA-Z0-9_]+)*)"
)
_PATH_REF = re.compile(r"`((?:schemas/autonomy|solana/idl|\.agents/skills)/[^\s`]+)`")
_RESEARCH_SCHEMA = "schemas/autonomy/qvet.perception_research.v1.json"


@dataclass(frozen=True, slots=True)
class Component:
    version: str
    kind: str
    status: str
    entry_point: str
    input_contract: str
    purpose: str
    fallback: str
    evidence: str
    verify_module: str
    owner: str


_COMPONENTS = (
    Component(
        HEALTH_POLICY,
        "deterministic_rule",
        "active_advisory",
        "qvet_autonomy/collection/health.py",
        "schemas/autonomy/qvet.device_health.v1.json",
        "summarize operational signals from signed capture windows",
        "hold on missing or invalid evidence",
        "signed synthetic capture and fault-injection regressions",
        "tests.autonomy.test_adaptive_collection",
        "capture worker",
    ),
    Component(
        COLLECTION_POLICY,
        "deterministic_ranking",
        "shadow",
        "qvet_autonomy/collection/planner.py",
        "schemas/autonomy/qvet.mission.v1.json",
        "rank uploads by expected incremental coverage per byte",
        "FIFO retained; no automatic enforcement",
        "held-out synthetic replay; spending gate failed",
        "scripts.evaluate_collection",
        "enterprise operations",
    ),
    Component(
        POLICY,
        "deterministic_rule",
        "active_reward_qualification",
        "qvet_autonomy/rewards/capture_value.py",
        "schemas/autonomy/qvet.reward_quote.v1.json",
        "price accepted coverage in atomic units",
        "reject ineligible captures; settlement remains separate",
        "signed synthetic capture and isolated-validator balance checks",
        "tests.autonomy.test_capture_rewards",
        "marketplace workflow",
    ),
)


def _module_exists(root: Path, module: str) -> bool:
    directory = root.joinpath(*module.split("."))
    return (
        directory.with_suffix(".py").is_file() or (directory / "__main__.py").is_file()
    )


def check_docs(root: Path, guides: tuple[Path, ...]) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    for path in guides:
        if not path.is_file():
            errors.append(f"{path}: guide is missing")
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for candidate in _LINK.findall(line):
                url = urlsplit(candidate)
                if url.scheme or url.netloc or not url.path:
                    continue
                destination = (path.parent / unquote(url.path)).resolve()
                if not destination.is_relative_to(root) or not destination.exists():
                    errors.append(f"{path}:{number}: broken internal link {candidate}")
            for module in _MODULE.findall(line):
                if not _module_exists(root, module):
                    errors.append(
                        f"{path}:{number}: missing Python entry point {module}"
                    )
            for reference in _PATH_REF.findall(line):
                if not (root / reference).is_file():
                    errors.append(
                        f"{path}:{number}: missing source reference {reference}"
                    )
    return errors


def check_contracts(root: Path) -> list[str]:
    errors: list[str] = []
    for relative in sorted(
        {item.input_contract for item in _COMPONENTS}
        | {"schemas/autonomy/qvet.capture_manifest.v1.json", _RESEARCH_SCHEMA}
    ):
        path = root / relative
        if not path.is_file():
            errors.append(f"missing schema {relative}")
            continue
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        if not str(schema["$id"]).endswith("/" + path.name):
            errors.append(f"schema identifier does not match {relative}")
        if path.name == "qvet.capture_manifest.v1.json":
            for properties, model in (
                (schema["properties"], SignedCapture),
                (schema["properties"]["manifest"]["properties"], CaptureManifest),
            ):
                if set(properties) != {
                    field.alias or key for key, field in model.model_fields.items()
                }:
                    errors.append(
                        "signed capture schema fields drifted from the API model"
                    )
    for entry in _COMPONENTS:
        if not (root / entry.entry_point).is_file() or not _module_exists(
            root, entry.verify_module
        ):
            errors.append(
                f"missing component source or verification module: {entry.version}"
            )
    idl = json.loads(
        (root / "solana/idl/qvet_marketplace.json").read_text(encoding="utf-8")
    )
    rust = (root / "solana/programs/qvet_marketplace/src/lib.rs").read_text(
        encoding="utf-8"
    )
    if {item["name"] for item in idl["instructions"]} != set(
        re.findall(r"\bpub fn ([a-z_]+)\(", rust)
    ):
        errors.append("marketplace IDL instructions drifted from Rust")
    return errors


def describe(root: Path) -> dict[str, object]:
    rows = [
        {
            **asdict(item),
            "training_data": None,
            "weights": None,
            "source_sha256": hashlib.sha256(
                (root / item.entry_point).read_bytes()
            ).hexdigest(),
        }
        for item in _COMPONENTS
    ]
    app = create_app(ApiSettings.from_environment())
    return {
        "schema": "qvet.autonomy_context/1",
        "components": rows,
        "research_replay": {
            "entry_point": "scripts.physical_ai_replay",
            "consumer": "qvet_autonomy.world.research_layer",
            "output_contract": _RESEARCH_SCHEMA,
            "status": "shadow",
            "model_families": ["logistic_regression", "random_forest"],
            "weights": "per-run ONNX files and SHA-256 in ignored research output",
            "runtime": "optional host CPU profile",
        },
        "api_routes": sorted(app.openapi()["paths"]),
        "guardrails": [
            "synthetic is not field evidence",
            "collection does not authorize a payout",
            "signer-free finalized reconciliation",
            "no deployment from this tool",
        ],
        "operations": {
            "upload": "qvet_autonomy.collection.spool",
            "checkout": "qvet_autonomy.api.corridor_checkout",
            "buyer": "scripts.corridor_consumer",
            "local_evidence": "scripts.verify_capture_value",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.check:
        guides = tuple(root / item for item in _GUIDES) + tuple(
            sorted((root / ".agents/skills").glob("qvet-*/SKILL.md"))
        )
        errors = check_docs(root, guides) + check_contracts(root)
        if errors:
            parser.exit(1, "\n".join(errors) + "\n")
        print("Autonomy context and contract references verified.")
    else:
        print(json.dumps(describe(root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
