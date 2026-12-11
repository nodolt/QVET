"""Generate and check QVET Autonomy's source-derived engineering index."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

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
_AUTONOMY_PROGRAMS = ("qvet_marketplace", "qvet_device_registry")
_UPSTREAM = {
    "official_docs": "https://solana.com/llms.txt",
    "official_docs_source": "https://api.github.com/repos/solana-foundation/solana-com/commits/main",
    "agent_skill": "https://api.github.com/repos/solana-foundation/solana-dev-skill/commits/main",
    "agave": "https://api.github.com/repos/anza-xyz/agave/releases/latest",
    "anchor": "https://api.github.com/repos/solana-foundation/anchor/releases/latest",
    "kit": "https://registry.npmjs.org/@solana%2Fkit/latest",
    "codama": "https://registry.npmjs.org/codama/latest",
    "kit_advisories": "https://api.github.com/advisories?ecosystem=npm&affects=%40solana%2Fkit&per_page=10",
}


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
    return errors


def _solana_workspace(root: Path) -> tuple[dict[str, object], list[str]]:
    errors: list[str] = []

    def read(path: str) -> str:
        return (root / path).read_text(encoding="utf-8")

    anchor = tomllib.loads(read("solana/Anchor.toml"))
    cargo = tomllib.loads(read("solana/Cargo.toml"))
    packages = tomllib.loads(read("solana/Cargo.lock"))["package"]
    anchor_config = anchor["toolchain"]["anchor_version"]
    resolved_anchor = {q["version"] for q in packages if q["name"] == "anchor-lang"}
    if resolved_anchor != {anchor_config}:
        errors.append("Anchor toolchain version differs from Cargo.lock")
    if anchor["provider"]["cluster"] != "localnet":
        errors.append("Anchor provider must default to localnet")
    members = cargo["workspace"]["members"]
    clusters = anchor["programs"]
    if {Path(item).name for item in members} != set(clusters["localnet"]):
        errors.append("Solana workspace members and localnet program IDs differ")
    idls: dict[str, str] = {}
    for name in _AUTONOMY_PROGRAMS:
        member = f"programs/{name}"
        raw = read(f"solana/idl/{name}.json")
        idl = json.loads(raw)
        rust = read(f"solana/{member}/src/lib.rs")
        identity = re.findall(r'declare_id!\("([^"]+)"\)', rust)
        if (
            member not in members
            or identity != [idl["address"]]
            or clusters["localnet"].get(name) != idl["address"]
            or any(
                name in entries and entries[name] != idl["address"]
                for entries in clusters.values()
            )
        ):
            errors.append(f"{name}: workspace, program and IDL address mismatch")
        instructions = idl["instructions"]
        if {item["name"] for item in instructions} != set(
            re.findall(r"\bpub fn ([a-z_]+)\(", rust)
        ):
            errors.append(f"{name}: IDL instructions drifted from Rust")
        if any(
            item["discriminator"]
            != list(hashlib.sha256(f"global:{item['name']}".encode()).digest()[:8])
            for item in instructions
        ):
            errors.append(f"{name}: instruction discriminator differs from Anchor ABI")
        idls[name] = hashlib.sha256(
            (root / f"solana/idl/{name}.json").read_bytes()
        ).hexdigest()
        if f"`solana/{member}/`" not in read("AGENTS.md"):
            errors.append(f"{name}: missing from AGENTS.md program inventory")
    client = read("lib/solana/marketplace/constants.ts")
    client_id = re.search(
        r'QVET_MARKETPLACE_PROGRAM_ADDRESS\s*=\s*address\(\s*"([^"]+)"', client
    )
    if client_id is None or client_id[1] != clusters["localnet"].get(
        "qvet_marketplace"
    ):
        errors.append("marketplace Kit client program address differs from localnet")
    ci = read(".github/workflows/autonomy.yml")
    validator_steps = re.findall(
        r"^\s*- run:.*?pnpm test:marketplace:local([^\n]*)", ci, re.MULTILINE
    )
    if not any("--device-proof " in f"{step} " for step in validator_steps):
        errors.append("CI has no protected --device-proof validator run")
    if not any("--device-proof" not in step for step in validator_steps):
        errors.append("CI has no separate legacy marketplace validator run")
    agave = re.search(r"/agave/releases/download/v([\d.]+)/", ci)
    kit = re.findall(
        r'^  ["\x27]@solana/kit@([\d.]+)["\x27]:$', read("pnpm-lock.yaml"), re.MULTILINE
    )
    scripts = json.loads(read("package.json"))["scripts"]
    if (
        agave is None
        or len(kit) != 1
        or "test:solana" not in scripts
        or "test:marketplace:local" not in scripts
    ):
        errors.append("missing pinned Agave/Kit version or Solana verification command")
    return {
        "program_members": members,
        "programs_by_cluster": clusters,
        "provider_default": anchor["provider"]["cluster"],
        "anchor": anchor_config,
        "agave": agave[1] if agave else None,
        "kit": kit[0] if len(kit) == 1 else None,
        "idl_sha256": idls,
        "validator_args": [step.strip() for step in validator_steps],
    }, errors


def check_solana(root: Path) -> list[str]:
    return _solana_workspace(root)[1]


def review_upstream(root: Path) -> dict[str, object]:
    sources: dict[str, object] = {}
    installed = _solana_workspace(root)[0]
    proposals: list[dict[str, object]] = []
    for name, url in _UPSTREAM.items():
        try:
            request = Request(url, headers={"User-Agent": "QVET-standards-review"})
            with urlopen(request, timeout=4) as response:
                raw = response.read(512 * 1024 + 1)
            if len(raw) > 512 * 1024:
                raise ValueError("source exceeds review budget")
            if name == "official_docs":
                value: object = hashlib.sha256(raw).hexdigest()
            elif name == "kit_advisories":
                value = [item["ghsa_id"] for item in json.loads(raw)]
            else:
                release = json.loads(raw)
                value = release.get(
                    "tag_name", release.get("version", release.get("sha"))
                )
                if not isinstance(value, str) or not value:
                    raise ValueError("missing upstream revision")
                current = installed.get(name)
                if isinstance(current, str) and value.removeprefix("v") != current:
                    proposals.append(
                        {
                            "component": name,
                            "current": current,
                            "upstream": value,
                            "status": "review-required",
                        }
                    )
            sources[name] = {"url": url, "observation": value, "status": "read"}
        except (OSError, ValueError, TypeError, KeyError) as error:
            sources[name] = {
                "url": url,
                "status": "unknown",
                "error": type(error).__name__,
            }
    return {
        "observed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "review_interval_days": 30,
        "installed": installed,
        "proposals": proposals,
        "sources": sources,
        "decision": "compare release notes and compatibility, then run local verification before adoption",
    }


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
        "solana": _solana_workspace(root)[0],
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--review-solana", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.check:
        guides = tuple(root / item for item in _GUIDES) + tuple(
            sorted((root / ".agents/skills").glob("qvet-*/SKILL.md"))
        )
        errors = check_docs(root, guides) + check_contracts(root) + check_solana(root)
        if errors:
            parser.exit(1, "\n".join(errors) + "\n")
        print("Autonomy context and contract references verified.")
    elif args.review_solana:
        print(json.dumps(review_upstream(root), sort_keys=True, indent=2))
    else:
        print(json.dumps(describe(root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
