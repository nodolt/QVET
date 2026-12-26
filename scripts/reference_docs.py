"""Render the reference tables that documents take from code."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

_PROGRAMS = ("qvet_marketplace", "qvet_device_registry")
_BLOCK = "<!-- generated:{name} -->\n\n{body}\n\n<!-- /generated:{name} -->"
_BLOCK_NAME = re.compile(r"<!-- generated:([\w-]+) -->")
_LOCATIONS = {
    "api-endpoints": "docs/autonomy/ENTERPRISE_API.md",
    "solana-programs": "docs/autonomy/SOLANA_PAYMENTS.md",
    "data-schemas": "docs/autonomy/DATA_CONTRACTS.md",
    "script-index": "scripts/README.md",
}
_GROUPS = (
    (
        "Checks and release",
        (
            "agent_skills.py",
            "api_reference.py",
            "api-reference.spec.ts",
            "autonomy_*.py",
            "ci_results.py",
            "context_mcp.py",
            "corridor_review.py",
            "maintenance_context.py",
            "pilot_contract.py",
            "reference_docs.py",
            "release_*.py",
            "skill_*.py",
            "verify_autonomy_demo.py",
            "verify_capture_value.py",
            "verify_pilot_bundle.py",
        ),
    ),
    ("Pilot operations", ("pilot_*.py", "protected_capture.py", "protection_*.py")),
    ("Corridor buyers", ("corridor_*.py",)),
    ("WorldGraph trial", ("worldgraph_*.py",)),
    ("Solana", ("solana/*",)),
    ("Website assets", ("*.mjs",)),
    ("Discontinued traffic application", ("verify_sumo_demo.py",)),
    ("Research and benchmarks", ("*",)),
)
# Files without a Python docstring. A new one needs an entry here.
_SUMMARIES = {
    "api-reference.spec.ts": "Browser check of the generated API reference.",
    "capture-visual-qa.mjs": "Capture website screenshots at the supported widths.",
    "generate-tbilisi-road-coverage.mjs": "Build the road cells used by the browser demo.",
    "octomap_ray_reference.cpp": "Offline OctoMap reference for ray evidence batches.",
    "solana/bench_coverage_commitments.ts": "Compare the size of coverage commitment formats.",
    "solana/release-preflight.ts": "Decode the on-chain accounts used by the preflight.",
    "solana/settle-devnet-demo.ts": "Read-only preflight of a cluster's programs, mint and campaign.",
    "solana/test-marketplace-local.ts": "Local validator test of escrow, payout and corridor sales.",
}


class ReferenceError(ValueError):
    """A reference table cannot be rendered from its source."""


def table(header: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> str:
    """Align cells the way Prettier does, so a rendered file stays formatted."""
    lines = [header, *rows]
    widths = [max(3, *(len(row[i]) for row in lines)) for i in range(len(header))]
    rendered = [
        "| " + " | ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)) + " |"
        for row in lines
    ]
    rendered.insert(1, "| " + " | ".join("-" * width for width in widths) + " |")
    return "\n".join(rendered)


def _code(items: list[str]) -> str:
    return ", ".join(f"`{item}`" for item in items) or "None"


def _load(root: Path, relative: str) -> dict[str, object]:
    return cast(
        dict[str, object], json.loads((root / relative).read_text(encoding="utf-8"))
    )


def endpoints() -> str:
    from qvet_autonomy.api.app import create_app
    from qvet_autonomy.api.recovery import settings_at

    with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        schema = create_app(settings_at(Path(directory))).openapi()
    rows = [
        (operation["tags"][0], path, method.upper(), operation.get("x-qvet-scope"))
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
    ]
    return table(
        ("Area", "Request", "Required scope"),
        [
            (area, f"`{method} {path}`", f"`{scope}`" if scope else "Public")
            for area, path, method, scope in sorted(rows, key=lambda row: row[:3])
        ],
    )


def _signers(accounts: list[dict[str, object]]) -> list[str]:
    found: list[str] = []
    for account in accounts:
        if "accounts" in account:
            found += _signers(cast(list[dict[str, object]], account["accounts"]))
        elif account.get("signer"):
            found.append(str(account["name"]))
    return found


def programs(root: Path) -> str:
    sections = []
    for name in _PROGRAMS:
        idl = _load(root, f"solana/idl/{name}.json")
        types = {
            str(item["name"]): cast(dict[str, list[dict[str, object]]], item["type"])
            for item in cast(list[dict[str, object]], idl["types"])
        }
        instructions = [
            (
                f"`{item['name']}`",
                _code(_signers(cast(list[dict[str, object]], item["accounts"]))),
                _code(
                    [
                        str(argument["name"])
                        for argument in cast(list[dict[str, object]], item["args"])
                    ]
                ),
            )
            for item in cast(list[dict[str, object]], idl["instructions"])
        ]
        accounts = [
            (
                f"`{item['name']}`",
                _code([str(f["name"]) for f in types[str(item["name"])]["fields"]]),
            )
            for item in cast(list[dict[str, object]], idl["accounts"])
        ]
        sections += [
            f"#### `{name}`",
            table(("Instruction", "Signers", "Arguments"), instructions),
            table(("Account", "Fields"), accounts),
        ]
    return "\n\n".join(sections)


def schemas(root: Path) -> str:
    from qvet_autonomy import contracts
    from qvet_autonomy.contracts._base import AutonomyContract
    from qvet_autonomy.replay import records

    models = {
        cls.schema: cls.__name__
        for module in (contracts, records)
        for cls in vars(module).values()
        if isinstance(cls, type)
        and issubclass(cls, AutonomyContract)
        and hasattr(cls, "schema")
    }
    rows = []
    for path in sorted((root / "schemas/autonomy").glob("*.json")):
        schema = _load(root, f"schemas/autonomy/{path.name}")
        properties = cast(dict[str, dict[str, object]], schema["properties"])
        identifier = str(properties.get("schema", {}).get("const", ""))
        rows.append(
            (
                f"[{path.name}](../../schemas/autonomy/{path.name})",
                f"`{identifier}`" if identifier else "Envelope",
                f"`{models[identifier]}`" if identifier in models else "",
                _code(
                    [
                        field
                        for field in cast(list[str], schema["required"])
                        if field not in ("schema", "schema_version")
                    ]
                ),
            )
        )
    return table(("Schema file", "Identifier", "Python class", "Required fields"), rows)


def _summary(path: Path, relative: str) -> str:
    if path.suffix == ".py":
        text = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
        text = text.splitlines()[0] if text else ""
    else:
        text = _SUMMARIES.get(relative, "")
    if not text:
        raise ReferenceError(f"scripts/{relative}: script has no summary")
    return text


def script_index(root: Path) -> str:
    folder = root / "scripts"
    grouped: dict[str, list[tuple[str, ...]]] = {title: [] for title, _ in _GROUPS}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if path.suffix not in (".py", ".ts", ".mjs", ".cpp"):
            continue
        title = next(
            title
            for title, patterns in _GROUPS
            if any(fnmatch(relative, pattern) for pattern in patterns)
        )
        grouped[title].append(
            (f"[{relative}]({relative})", _summary(path, relative).replace("|", "\\|"))
        )
    return "\n\n".join(
        f"## {title}\n\n" + table(("Script", "Purpose"), rows)
        for title, rows in grouped.items()
        if rows
    )


def sync(root: Path, *, write: bool = False) -> list[str]:
    """Compare every generated table with its source, or refresh it."""
    errors: list[str] = []
    for name, relative in _LOCATIONS.items():
        path = root / relative
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        if _BLOCK_NAME.findall(text).count(name) != 1:
            errors.append(f"{relative}: needs exactly one generated block {name}")
            continue
        try:
            body = {
                "api-endpoints": endpoints,
                "solana-programs": lambda: programs(root),
                "data-schemas": lambda: schemas(root),
                "script-index": lambda: script_index(root),
            }[name]()
        except ReferenceError as error:
            errors.append(str(error))
            continue
        start, end = (
            text.index(f"<!-- generated:{name} -->"),
            text.find(f"<!-- /generated:{name} -->"),
        )
        if end < start:
            errors.append(f"{relative}: generated block {name} is not closed")
            continue
        block = _BLOCK.format(name=name, body=body)
        current = text[start : end + len(f"<!-- /generated:{name} -->")]
        if current == block:
            continue
        if write:
            path.write_text(text.replace(current, block), encoding="utf-8")
        else:
            errors.append(
                f"{relative}: {name} differs from the code; "
                "run python -m scripts.autonomy_context --write-docs"
            )
    return errors
