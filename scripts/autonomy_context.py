"""Generate and check QVET Autonomy's source-derived engineering index."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from jsonschema import Draft202012Validator

from scripts.maintenance_context import (
    ContextError,
    canonical,
    load_context,
    verify_profile,
)

_GUIDES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".cursor/rules/backend-safety.mdc",
    "docs/autonomy/ENTERPRISE_API.md",
    "docs/autonomy/RELEASE.md",
    "docs/autonomy/INTELLIGENCE.md",
    "docs/autonomy/AGENT_TOOLING.md",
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


def _components() -> tuple[Component, ...]:
    from qvet_autonomy.collection.health import HEALTH_POLICY
    from qvet_autonomy.collection.planner import COLLECTION_POLICY
    from qvet_autonomy.rewards.capture_value import POLICY

    return (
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
    package = root / "package.json"
    tasks = json.loads(package.read_bytes())["scripts"] if package.is_file() else {}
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
            for task in re.findall(
                r"\bpnpm(?:\.cmd)? (?:run )?([\w-]+:[\w:-]+|lint|build)\b", line
            ):
                if task not in tasks:
                    errors.append(f"{path}:{number}: missing package script {task}")
            for test in re.findall(r"\btests(?:\.[a-zA-Z0-9_]+)*\.test_\w+\b", line):
                if not _module_exists(root, test):
                    errors.append(f"{path}:{number}: missing test module {test}")
    return errors


def check_validator_steps(ci: str) -> list[str]:
    """Check the actual validator job, including scope, order and failure propagation."""
    job = re.search(
        r"^  local-validator:\n(.*?)(?=^  [\w-]+:|\Z)", ci, re.MULTILINE | re.DOTALL
    )
    if not job:
        return ["missing local-validator job"]
    blocks = re.split(r"^      - ", job[1], flags=re.MULTILINE)
    pilot = "QVET_PILOT_RUN: .tmp/recovery"
    bootstrap = 'QVET_SBF_BOOTSTRAP: "1"'
    expected = [
        ('mkdir -p .tmp "$QVET_PILOT_RUN"', "legacy"),
        ("pnpm test:marketplace:local --evidence-dir .tmp/ci-evidence", "legacy"),
        ('python -m scripts.release_rehearsal "$QVET_PILOT_RUN"', "legacy"),
        (
            "mkdir -p .tmp && pnpm test:marketplace:local --device-proof --useful-coverage --evidence-dir .tmp/ci-device-evidence",
            "protected",
        ),
    ]
    errors = []
    last = 0
    for index, (command, variant) in enumerate(expected):
        positions = [
            i
            for i, block in enumerate(blocks)
            if f"        run: {command}" in block.splitlines()
        ]
        if len(positions) != 1 or positions[0] <= last:
            errors.append(
                f"missing, duplicate or out-of-order {variant} validator step {index + 1}"
            )
            continue
        last = positions[0]
        step = blocks[last].splitlines()
        actual = {s.strip() for s in step if s.startswith("          ")}
        required = {pilot} if variant == "legacy" else set()
        if index in (1, 3):
            required.add(bootstrap)
        if (
            f"        if: matrix.proof == '{variant}'" not in step
            or actual != required
            or "        env:" not in step
            or any("continue-on-error:" in s for s in step)
        ):
            errors.append(
                f"wrong condition or environment for {variant} validator step {index + 1}"
            )
    if ci.count("QVET_PILOT_RUN:") != 3:
        errors.append("legacy rehearsal path must stay local to its three steps")
    return errors


def check_contracts(root: Path) -> list[str]:
    from qvet_autonomy.api.device_proof import CaptureManifest, SignedCapture

    components = _components()
    errors: list[str] = []
    for relative in sorted(
        {item.input_contract for item in components}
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
    for entry in components:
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
    errors.extend(check_validator_steps(ci))
    validator_steps = re.findall(
        r"^        run: .*?pnpm test:marketplace:local([^\n]*)", ci, re.MULTILINE
    )
    if not any(
        {"--device-proof", "--useful-coverage"}.issubset(step.split())
        for step in validator_steps
    ):
        errors.append(
            "CI has no protected --device-proof --useful-coverage validator run"
        )
    if not any("--device-proof" not in step for step in validator_steps):
        errors.append("CI has no separate legacy marketplace validator run")
    agave = re.search(r"/agave/releases/download/v([\d.]+)/", ci)
    kit = re.findall(
        r'^  ["\x27]@solana/kit@([\d.]+)["\x27]:$', read("pnpm-lock.yaml"), re.MULTILINE
    )
    package = json.loads(read("package.json"))
    scripts = package["scripts"]
    node_engines = package.get("engines", {}).get("node", "")
    ci_nodes = set(re.findall(r'node-version:\s*["\x27]?(\d+\.\d+\.\d+)["\x27]?', ci))
    if len(ci_nodes) != 1 or any(
        node_engines != version.split(".")[0] + ".x" for version in ci_nodes
    ):
        errors.append("CI Node version differs from package.json supported major")
    pnpm = package.get("packageManager", "")
    if (
        not re.fullmatch(r"pnpm@\d+\.\d+\.\d+", pnpm)
        or "pnpm install --frozen-lockfile" not in ci
    ):
        errors.append("CI must use a pinned pnpm and frozen installation")
    skill_path = root / ".agents/skills/qvet-solana-boundaries/SKILL.md"
    skill = (
        re.search(
            r"/solana-dev-skill/tree/([0-9a-f]{40})/",
            skill_path.read_text(encoding="utf-8"),
        )
        if skill_path.is_file()
        else None
    )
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
        "node": next(iter(ci_nodes)) if len(ci_nodes) == 1 else None,
        "node_engines": node_engines,
        "pnpm": pnpm,
        "agent_skill": skill[1] if skill else None,
        "idl_sha256": idls,
        "validator_args": [step.strip() for step in validator_steps],
    }, errors


def check_solana(root: Path) -> list[str]:
    return _solana_workspace(root)[1]


def review_upstream(root: Path) -> dict[str, object]:
    sources: dict[str, object] = {}
    installed = _solana_workspace(root)[0]
    proposals: list[dict[str, object]] = []
    urls = dict(_UPSTREAM)
    node_engines = installed.get("node_engines")
    if isinstance(node_engines, str) and re.fullmatch(r"\d+\.x", node_engines):
        urls["node"] = f"https://nodejs.org/dist/latest-v{node_engines}/SHASUMS256.txt"
    for name, url in urls.items():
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
                if name == "node":
                    node_artifact = re.search(
                        rb"node-v(\d+\.\d+\.\d+)-linux-x64\.tar\.xz", raw
                    )
                    value = node_artifact[1].decode() if node_artifact else None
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
                "error": f"HTTP {error.code}"
                if isinstance(error, HTTPError)
                else type(error).__name__,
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
    from qvet_autonomy.api.app import ApiSettings, create_app

    rows = [
        {
            **asdict(item),
            "training_data": None,
            "weights": None,
            "source_sha256": hashlib.sha256(
                (root / item.entry_point).read_bytes()
            ).hexdigest(),
        }
        for item in _components()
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
    mode.add_argument("--subsystems", action="store_true", help="List subsystems")
    mode.add_argument("--subsystem", metavar="ID", help="Read one task packet")
    mode.add_argument("--read-resource", metavar="URI", help="Read one named resource")
    mode.add_argument(
        "--verify-profile", metavar="ID", help="Run bounded local fixture checks"
    )
    parser.add_argument(
        "--text", action="store_true", help="Render a task packet for a person"
    )
    args = parser.parse_args()
    if args.text and args.subsystem is None:
        parser.error("--text requires --subsystem")
    root = Path(__file__).resolve().parent.parent
    if args.check:
        guides = tuple(root / item for item in _GUIDES) + tuple(
            sorted((root / ".agents/skills").glob("qvet-*/SKILL.md"))
        )
        errors = check_docs(root, guides) + check_contracts(root) + check_solana(root)
        try:
            load_context(root)
        except ContextError as error:
            errors.append(str(error))
        if errors:
            parser.exit(1, "\n".join(errors) + "\n")
        print("Autonomy context and contract references verified.")
    elif args.review_solana:
        print(json.dumps(review_upstream(root), sort_keys=True, indent=2))
    elif (
        args.subsystems
        or args.subsystem is not None
        or args.read_resource is not None
        or args.verify_profile is not None
    ):
        try:
            context = load_context(root)
        except ContextError as error:
            parser.exit(1, f"{error}\n")
        try:
            if args.verify_profile is not None:
                report, status = verify_profile(root, args.verify_profile)
                sys.stdout.buffer.write(canonical(report).encode())
                parser.exit(status)
            uri = "qvet://subsystems"
            if args.subsystem is not None:
                uri = f"{uri}/{args.subsystem}/contract"
            elif args.read_resource is not None:
                uri = args.read_resource
            packet = context.read(uri)
            if args.text:
                print(json.dumps(json.loads(packet), indent=2))
            else:
                sys.stdout.buffer.write(packet.encode())
        except ContextError as error:
            parser.exit(2, f"{error}\n")
    else:
        print(json.dumps(describe(root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
