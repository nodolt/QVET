"""Run the synthetic pilot from the checkout with installed offline prerequisites."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import mkdtemp
from threading import Event, Thread


def monitor(root: Path, stop: Event) -> None:
    import psutil  # type: ignore[import-untyped]

    parent = psutil.Process()
    with (root / "pressure.jsonl").open("a", encoding="utf8") as out:
        while not stop.is_set():
            row: dict[str, object] = {
                "utc_ms": time.time_ns() // 10**6,
                "available": psutil.virtual_memory().available,
                "host_cpu": psutil.cpu_percent(),
            }
            rss = 0
            for proc in [parent, *parent.children(recursive=True)]:
                try:
                    rss += proc.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    row["partial"] = True
            row["host_tree_rss"] = rss
            if (root / "stages.jsonl").exists():
                connection = HTTPConnection("127.0.0.1", 8899, timeout=1)
                try:
                    payload = [
                        {"jsonrpc": "2.0", "method": "getHealth", "id": 0},
                        *[
                            {
                                "jsonrpc": "2.0",
                                "method": "getSlot",
                                "params": [{"commitment": mode}],
                                "id": i,
                            }
                            for i, mode in enumerate(("processed", "finalized"), 1)
                        ],
                    ]
                    connection.request(
                        "POST",
                        "/",
                        json.dumps(payload),
                        {"Content-Type": "application/json"},
                    )
                    values = {
                        item["id"]: item.get("result")
                        for item in json.loads(connection.getresponse().read())
                    }
                    row.update(
                        healthy=values[0] == "ok",
                        processed=values[1],
                        finalized=values[2],
                    )
                except (HTTPException, OSError, ValueError, KeyError, TypeError):
                    row["healthy"] = False
                finally:
                    connection.close()
            print(json.dumps(row), file=out, flush=True)
            stop.wait(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extended", action="store_true")
    args = parser.parse_args()
    scratch = Path(".tmp")
    subprocess.run(["git", "check-ignore", "-q", ".tmp/pilot-local/probe"], check=True)
    if scratch.is_symlink() or scratch.resolve().parent != Path.cwd().resolve():
        raise ValueError("use a local scratch folder")
    scratch.mkdir(exist_ok=True)
    root = Path(mkdtemp(prefix="pilot-local-", dir=scratch)).resolve()
    print(root, flush=True)
    env = {
        **os.environ,
        "QVET_PYTHON": sys.executable,
        "QVET_PILOT_RUN": str(root),
        "CARGO_NET_OFFLINE": "true",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    for key in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "PYTHONPATH",
    ):
        env.pop(key, None)
    python = [sys.executable, "-B", "-m"]
    commands = [
        [
            *python,
            "unittest",
            "tests.autonomy.test_pilot_controls",
            "tests.autonomy.test_capture_protection",
            "tests.autonomy.test_pilot_recovery",
        ],
        [*python, "scripts.pilot_service", str(root / "service")],
        [
            *python,
            "scripts.pilot_capacity",
            str(root / "load"),
            *(["--extended"] if args.extended else []),
        ],
        [
            "node",
            "scripts/solana/test-marketplace-local.ts",
            "--evidence-dir",
            str(root / "ledger"),
            *(["--x402"] if args.extended else []),
        ],
    ]
    for command in commands:
        start = time.monotonic()
        stop = Event()
        sampler = Thread(target=monitor, args=(root, stop))
        sampler.start()
        try:
            result = subprocess.run(
                command, env=env, stdout=subprocess.DEVNULL, check=False
            )
        finally:
            stop.set()
            sampler.join()
        print(
            json.dumps(
                {
                    "stage": command[3]
                    if command[0] == sys.executable
                    else "isolated validator",
                    "exit": result.returncode,
                    "elapsed_s": round(time.monotonic() - start, 2),
                }
            ),
            flush=True,
        )
        result.check_returncode()
    print((root / "recovery/results.json").read_text())


if __name__ == "__main__":
    main()
