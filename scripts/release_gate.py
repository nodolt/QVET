"""Check reproducible, credential-free release evidence without network access."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.release_checks import (
    FILE,
    ROOT,
    WIRE,
    digest,
    execute,
    require,
    source,
    verify_api,
)

QUICK = ("pins", "api", "writer", "reader", "restart")


def inputs() -> list[str]:
    return sorted(
        p.relative_to(ROOT).as_posix()
        for directory in (
            "scripts",
            "qvet_autonomy",
            "qvet_demo",
            "tests",
            "schemas",
            "native/x402-buyer/src",
            "native/x402-buyer/examples",
            "native/ray-evidence/src",
            "solana/programs",
        )
        for p in (ROOT / directory).rglob("*")
        if p.is_file()
        and p.suffix in {".py", ".json", ".rs", ".toml"}
        and not {"__pycache__", "target"}.intersection(p.parts)
    ) + [
        "requirements-release.txt",
        "package.json",
        "native/x402-buyer/Cargo.toml",
        "native/ray-evidence/Cargo.toml",
        "solana/Cargo.toml",
        "requirements-autonomy.txt",
        "pnpm-lock.yaml",
        "solana/Cargo.lock",
        "native/x402-buyer/Cargo.lock",
        "native/ray-evidence/Cargo.lock",
        ".github/workflows/autonomy.yml",
    ]


def identify() -> str:
    return source(inputs())


def write(directory: Path) -> None:
    directory.mkdir(parents=True)
    run_id = identify()
    statuses: dict[str, dict[str, object]] = {}
    py = sys.executable
    corpus = directory / "corpus"

    def record(lane: str, code: int) -> None:
        statuses[lane] = {"source": identify(), "exit": code}
        (directory / "summary.json").write_text(
            json.dumps(
                {"schema": 1, "source": run_id, "cases": 70, "checks": statuses},
                sort_keys=True,
            )
        )

    for name, args in [
        ("pins", ["scripts.release_checks", "pins"]),
        ("api", ["scripts.release_checks", "api", str(directory)]),
        ("writer", ["scripts.release_corpus", "write", str(corpus)]),
        ("reader", ["scripts.release_corpus", "read", str(corpus)]),
        (
            "restart",
            [
                "unittest",
                "-v",
                "tests.autonomy.test_release_restart",
                "tests.autonomy.test_capture_protection",
                "tests.autonomy.test_protection_lifecycle",
                "tests.autonomy.test_pilot_recovery",
            ],
        ),
    ]:
        try:
            execute(py, "-B", "-m", *args)
        except subprocess.CalledProcessError as exc:
            record(name, exc.returncode)
            raise
        record(name, 0)
    verify(directory)
    controls(directory)


def verify(directory: Path) -> None:
    data = json.loads((directory / "summary.json").read_bytes())
    current = identify()
    require(
        data.get("source") == current and data.get("schema") == 1,
        "Different source or format",
    )
    require(
        data["checks"] == {k: {"source": current, "exit": 0} for k in QUICK},
        "Missing, failed or mixed-source result",
    )
    require(
        verify_api(directory / "API-cases.csv") == data["cases"] == 70,
        "Case count drift",
    )
    raw = (directory / "openapi.json").read_bytes()
    require(
        digest(raw) == FILE
        and digest(
            json.dumps(json.loads(raw), sort_keys=True, separators=(",", ":")).encode()
        )
        == WIRE,
        "API changed",
    )
    corpus = directory / "corpus"
    entries = json.loads((corpus / "index.json").read_bytes())
    files = entries["files"]
    required = {
        "signed.json",
        "instruction.bin",
        "account-0.bin",
        "account-1.bin",
        "account-2.bin",
        "settlement.json",
        "public.txt",
        "recording.mcap",
        "chunk-0.json",
        "purchases.sqlite3",
    }
    required.update(
        name.format(i)
        for i in (1, 2)
        for name in (
            "road-{}.geojson",
            "manifest-{}.json",
            "receipt-{}.txt",
            "signature-{}.txt",
            "transaction-{}.bin",
        )
    )
    require(
        entries["schema"] == "qvet.compatibility/1"
        and required <= files.keys()
        and files
        == {
            p.name: digest(p.read_bytes())
            for p in corpus.iterdir()
            if p.is_file() and p.name != "index.json"
        },
        "Incomplete or altered corpus",
    )
    print("Release fixture checks passed", current)


def controls(directory: Path) -> None:
    """Exercise rejection on disposable evidence without altering the accepted run."""
    for case in ("missing", "count", "failed", "identity", "status", "contract"):
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "trial"
            shutil.copytree(directory, copy)
            summary = copy / "summary.json"
            data = json.loads(summary.read_bytes())
            if case == "missing":
                del data["checks"]["reader"]
            elif case == "count":
                data["cases"] += 1
            elif case == "failed":
                data["checks"]["writer"]["exit"] = 1
            elif case == "identity":
                data["checks"]["api"]["source"] = "different"
            elif case == "contract":
                (copy / "openapi.json").write_bytes(b"{}")
            else:
                path = copy / "API-cases.csv"
                path.write_text(path.read_text().replace(",pass", ",fail", 1))
            summary.write_text(json.dumps(data))
            try:
                verify(copy)
            except ValueError:
                print("Rejected", case)
            else:
                raise ValueError("Gate accepted " + case)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("directory", type=Path)
    options = parser.parse_args()
    try:
        (write if options.action == "run" else verify)(options.directory.resolve())
    except (
        OSError,
        KeyError,
        TypeError,
        ValueError,
        subprocess.CalledProcessError,
    ) as exc:
        raise SystemExit(f"Release evidence rejected: {exc}") from exc
