"""Portable pre-recording verification for the QVET SUMO demo suite."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from qvet_demo.telemetry.stream_server import DigitalTwinStreamServer


@dataclass(frozen=True, slots=True)
class VerificationStep:
    name: str
    command: tuple[str, ...]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify both SUMO scenarios, reports, and the telemetry stream"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=10,
        help="Simulation duration per scenario in seconds",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.duration <= 0:
        raise SystemExit("--duration must be positive")
    steps = (
        VerificationStep(
            "4x4 grid",
            (
                sys.executable,
                "-m",
                "qvet_demo.cli.qvet",
                "simulate",
                "--scenario",
                "4x4",
                "--duration",
                str(args.duration),
                "--plain",
            ),
        ),
        VerificationStep(
            "Ingolstadt 16-intersection benchmark",
            (
                sys.executable,
                "-m",
                "qvet_demo.cli.qvet",
                "simulate",
                "--scenario",
                "network_16_benchmark",
                "--duration",
                str(args.duration),
                "--plain",
            ),
        ),
        VerificationStep(
            "comparison report",
            (
                sys.executable,
                "-m",
                "qvet_demo.cli.qvet",
                "report",
                "--plain",
            ),
        ),
    )
    results: list[dict[str, object]] = []
    for step in steps:
        completed = subprocess.run(
            step.command,
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        results.append(
            {
                "name": step.name,
                "passed": completed.returncode == 0,
                "returncode": completed.returncode,
            }
        )
        if completed.returncode != 0:
            print(completed.stdout, end="")
            print(completed.stderr, end="", file=sys.stderr)
            print(json.dumps({"passed": False, "steps": results}, sort_keys=True))
            return completed.returncode
    stream_result = asyncio.run(_verify_stream_server())
    results.append(stream_result)
    report_path = REPOSITORY_ROOT / "outputs" / "demo_report.md"
    passed = bool(stream_result["passed"]) and report_path.is_file()
    print(
        json.dumps(
            {
                "passed": passed,
                "python": sys.version.split()[0],
                "report": str(report_path.relative_to(REPOSITORY_ROOT)),
                "steps": results,
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1


async def _verify_stream_server() -> dict[str, object]:
    server = DigitalTwinStreamServer(
        host="127.0.0.1",
        port=0,
        scenario="4x4",
        seed=42,
        rate_hz=10,
    )
    port = await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    key = base64.b64encode(b"qvet-demo-verification").decode("ascii")
    writer.write(
        (
            "GET / HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
    )
    await writer.drain()
    response = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=2.0)
    header = await asyncio.wait_for(reader.readexactly(2), timeout=2.0)
    payload_length = header[1] & 0x7F
    if payload_length == 126:
        payload_length = int.from_bytes(await reader.readexactly(2), "big")
    elif payload_length == 127:
        payload_length = int.from_bytes(await reader.readexactly(8), "big")
    payload = await asyncio.wait_for(reader.readexactly(payload_length), timeout=2.0)
    message: object = json.loads(payload.decode("utf-8"))
    writer.close()
    await writer.wait_closed()
    await server.stop()
    valid_message = (
        isinstance(message, dict)
        and message.get("schema") == "qvet.digital-twin.v1"
        and message.get("scenario") == "4x4"
    )
    return {
        "name": "digital twin WebSocket stream",
        "passed": b"101 Switching Protocols" in response and valid_message,
        "port": port,
    }


if __name__ == "__main__":
    raise SystemExit(main())
