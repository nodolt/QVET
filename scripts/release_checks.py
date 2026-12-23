"""Repeatable local release gates. Uses only disposable fixtures and build tools."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUST = ("native/x402-buyer", "solana", "native/ray-evidence")
PINS = "requirements-release.txt"
WIRE = "f023c2a2958afe1d35891248f0cebfd9faed98613695e8f469b1ef11fb356914"
FILE = (
    "2f9592f40c803fe4379cbc1b9c256c557de90cb405a45e378ae6facbc906a9f8"
    if os.linesep == "\r\n"
    else "4043e7fd019dec5b8f9651bda421c4b208a7d9bef97bef5feeea2187180404d3"
)


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def execute(
    *args: str, extra: dict[str, str] | None = None, rust_report: Path | None = None
) -> None:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        not in {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "QVET_API_CASES"}
    }
    env.update(
        PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", NEXT_TELEMETRY_DISABLED="1"
    )
    cmd = shutil.which(args[0])
    require(
        cmd is not None,
        f"Missing {args[0]}. Install the declared release prerequisite and retry.",
    )
    print("+", *args, flush=True)
    result = subprocess.run(
        [cmd or args[0], *args[1:]],
        cwd=ROOT,
        env=env | (extra or {}),
        stdout=subprocess.PIPE if rust_report else None,
        text=True,
        check=False,
    )
    if rust_report is not None:
        print(result.stdout, end="")
        counts = re.findall(
            r"^test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored;",
            result.stdout,
            re.MULTILINE,
        )
        if counts:
            totals = [sum(map(int, col)) for col in zip(*counts, strict=True)]
            rust_report.write_text(
                json.dumps(
                    {
                        "commit": os.environ["GITHUB_SHA"],
                        "passed": totals[0],
                        "failed": totals[1],
                        "ignored": totals[2],
                    }
                )
            )
    result.check_returncode()


def pins() -> None:
    require(sys.version_info[:2] == (3, 12), "Use Python 3.12 (CI uses 3.12.14)")
    require(
        not os.getenv("PYTHONPATH") and sys.prefix != sys.base_prefix,
        "Run inside an isolated environment without PYTHONPATH",
    )
    for line in (
        (ROOT / "requirements-autonomy.txt").read_text()
        + "\n"
        + (ROOT / PINS).read_text()
    ).splitlines():
        if not line or line.startswith(("#", "-r ")):
            continue
        name, version = line.split("==")
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError as exc:
            raise ValueError(f"Missing {name}=={version}. Reinstall {PINS}") from exc
        require(
            dist.version == version
            and Path(str(dist.locate_file("")))
            .resolve()
            .is_relative_to(Path(sys.prefix).resolve()),
            f"Install {name}=={version} into the release environment",
        )
        print(name, dist.version)
    print(sys.executable, sys.version)


def prepare(offline: bool) -> None:
    require(sys.version_info[:2] == (3, 12), "Start with Python 3.12")
    require(
        not (ROOT / ".venv").exists() and not (ROOT / "node_modules").exists(),
        "Use a fresh source copy without .venv or node_modules",
    )
    py = str(
        ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    if offline:
        execute("uv", "venv", "--offline", "--python", sys.executable, ".venv")
        execute("uv", "pip", "install", "--offline", "--python", py, "-r", PINS)
    else:
        execute(sys.executable, "-m", "venv", ".venv")
        execute(py, "-m", "pip", "install", "--disable-pip-version-check", "-r", PINS)
    execute(py, "-m", "scripts.release_checks", "pins")
    declared = json.loads((ROOT / "package.json").read_bytes())["packageManager"]
    pn = shutil.which("pnpm")
    require(
        bool(pn), "Install Node 22.23.3 and activate Corepack for the declared pnpm"
    )
    actual = subprocess.check_output([pn or "pnpm", "--version"], text=True).strip()
    require(declared == "pnpm@" + actual, "Activate " + declared + " through Corepack")
    for binary in ("node", "pnpm", "cargo", "rustc"):
        execute(binary, "--version")
    execute("pnpm", "install", "--frozen-lockfile", *(["--offline"] if offline else []))


def host(sub: str) -> None:
    manifest = sub + "/Cargo.toml"
    execute("cargo", "fmt", "--all", "--manifest-path", manifest, "--", "--check")
    for task in ("test", "clippy", "build"):
        args = ["--locked", "--workspace", "--manifest-path", manifest]
        if task != "build":
            args += ["--all-targets"]
        if task == "clippy":
            args += ["--", "-D", "warnings"]
        report = os.environ.get("QVET_HOST_COUNTS") if task == "test" else None
        execute("cargo", task, *args, rust_report=Path(report) if report else None)


def source(paths: list[str], base: Path = ROOT) -> str:
    files = {s: digest((base / s).read_bytes()) for s in paths}
    return digest(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def expected() -> dict[tuple[str, str, str], tuple[int, str, str]]:
    from tests.autonomy.release_policy import POLICY, cases, route

    return {
        (*route(op), case): (status, op.scope, op.owner)
        for op in POLICY
        for case, status in cases(op).items()
    }


def verify_api(path: Path) -> int:
    with path.open(encoding="utf8", newline="") as stream:
        records = list(csv.DictReader(stream))
    wanted = expected()
    require(
        len(wanted) == 70 and len(records) == len(wanted),
        "Missing or duplicate API cases",
    )
    for row in records:
        k = row["method"], row["path"], row["case"]
        policy = wanted.pop(k, None)
        require(
            policy is not None
            and row["observed"] == row["expected"] == str(policy[0])
            and (row["scope"], row["ownership"]) == policy[1:]
            and row["result"] == "pass"
            and row["test_id"] == f"ApiMatrix/{'/'.join(k)}",
            "API case mismatch",
        )
    require(not wanted, "Missing API operation")
    return len(records)


def api(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "API-cases.csv"
    wire = directory / "openapi.json"
    execute(sys.executable, "-B", "-m", "scripts.pilot_contract", str(wire))
    raw = wire.read_bytes()
    require(
        digest(raw) == FILE
        and digest(
            json.dumps(json.loads(raw), sort_keys=True, separators=(",", ":")).encode()
        )
        == WIRE,
        "OpenAPI drift",
    )
    execute(
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "-v",
        "tests.autonomy.test_api_matrix",
        extra={"QVET_API_CASES": str(path)},
    )
    print("API cases", verify_api(path))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("prepare").add_argument("--offline", action="store_true")
    modes.add_parser("pins")
    modes.add_parser("host").add_argument("manifest", choices=RUST)
    modes.add_parser("api").add_argument("directory", type=Path)
    archive = modes.add_parser("archive")
    archive.add_argument("manifest", choices=RUST[:2])
    archive.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        prepare(args.offline)
    elif args.command == "pins":
        pins()
    elif args.command == "host":
        host(args.manifest)
    elif args.command == "api":
        api(args.directory.resolve())
    elif args.command == "archive":
        reader = "read_archive" if args.manifest == "solana" else "read_receipts"
        execute(
            "cargo",
            "run",
            "--locked",
            "--manifest-path",
            args.manifest + "/Cargo.toml",
            "--example",
            reader,
            "--",
            str(args.directory.resolve()),
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Release verification failed: {error}") from error
