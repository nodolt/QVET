"""Disposable loopback Prometheus and Alertmanager verification with synthetic faults."""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

NAMES = (
    "worker_unhealthy",
    "protection_aged",
    "coverage_unknown",
    "purchase_pending",
    "metrics_stale",
)


def address() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{sock.getsockname()[1]}"


def wait(predicate: Callable[[], bool]) -> None:
    end = time.monotonic() + 55
    while time.monotonic() < end:
        try:
            if predicate():
                return
        except (OSError, ValueError, KeyError):
            time.sleep(0.2)
        time.sleep(0.3)
    raise TimeoutError("observation deadline exceeded")


@contextmanager
def running(args: list[str], log: Path) -> Iterator[None]:
    with log.open("ab") as out, subprocess.Popen(args, stdout=out, stderr=out) as proc:
        try:
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


def exercise(bin_dir: Path, root: Path, output: Path) -> None:
    prom, am = address(), address()
    opener = build_opener(ProxyHandler({}))
    events: list[dict[str, object]] = []
    fault = False
    start = time.time()

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            data = "".join(f"qvet_{key} {int(fault)}\n" for key in NAMES[:-1])
            data += f"qvet_heartbeat_seconds {start if fault else time.time()}\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.end_headers()
            self.wfile.write(data.encode())

        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            if length > 65536:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(length))
            for alert in payload["alerts"]:
                events.append(
                    {
                        "name": alert["labels"]["alertname"],
                        "state": alert["status"],
                        "start": alert["startsAt"],
                        "end": alert["endsAt"],
                        "received": time.time(),
                    }
                )
            self.send_response(200)
            self.end_headers()

    def query(expr: str) -> list[dict[str, object]]:
        url = f"http://{prom}/api/v1/query?" + urlencode({"query": expr})
        with opener.open(url, timeout=2) as response:
            rows: list[dict[str, object]] = json.load(response)["data"]["result"]
            return rows

    def done(state: str) -> bool:
        return {e["name"] for e in events if e["state"] == state} == set(NAMES)

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server,
        ExitStack() as stack,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        local = f"127.0.0.1:{server.server_port}"
        rules = {
            "groups": [
                {
                    "name": "pilot",
                    "rules": [
                        {
                            "alert": k,
                            "expr": f"qvet_{k} == 1"
                            if k != NAMES[-1]
                            else "time() - qvet_heartbeat_seconds > 3 or absent(qvet_heartbeat_seconds)",
                        }
                        for k in NAMES
                    ],
                }
            ]
        }
        (root / "rules.yml").write_text(json.dumps(rules))
        config = {
            "global": {
                "scrape_interval": "1s",
                "evaluation_interval": "1s",
                "scrape_timeout": "900ms",
            },
            "rule_files": [str(root / "rules.yml")],
            "scrape_configs": [
                {"job_name": "local", "static_configs": [{"targets": [local]}]}
            ],
            "alerting": {"alertmanagers": [{"static_configs": [{"targets": [am]}]}]},
        }
        (root / "prom.yml").write_text(json.dumps(config))
        route = {
            "route": {
                "receiver": "private",
                "group_by": ["alertname"],
                "group_wait": "1s",
                "group_interval": "2s",
                "repeat_interval": "5m",
            },
            "receivers": [
                {
                    "name": "private",
                    "webhook_configs": [
                        {"url": f"http://{local}/alerts", "send_resolved": True}
                    ],
                }
            ],
        }
        (root / "am.yml").write_text(json.dumps(route))
        stack.enter_context(
            running(
                [
                    str(bin_dir / "prometheus-alertmanager"),
                    "--cluster.listen-address=",
                    "--web.listen-address=" + am,
                    "--config.file=" + str(root / "am.yml"),
                    "--storage.path=" + str(root / "am"),
                ],
                root / "am.log",
            )
        )
        args = [
            str(bin_dir / "prometheus"),
            "--config.file=" + str(root / "prom.yml"),
            "--web.listen-address=" + prom,
            "--storage.tsdb.path=" + str(root / "data"),
            "--storage.tsdb.retention.time=1h",
        ]
        with running(args, root / "prom.log"):
            wait(lambda: len(query("qvet_worker_unhealthy")) == 1)
            cut = int(time.time())
            time.sleep(2)
            cut = int(time.time())
        with running(args, root / "prom.log"):
            wait(lambda: len(query(f"qvet_worker_unhealthy @ {cut}")) == 1)
            history = query(f"qvet_worker_unhealthy @ {cut}")
            fault = True
            wait(lambda: done("firing"))
            active = query('ALERTS{alertstate="firing"}')
            time.sleep(6)
            fault = False
            wait(lambda: done("resolved"))
            time.sleep(3)
            result = {
                "history": history,
                "cut": cut,
                "rules": rules,
                "events": events,
                "active": len(active),
                "deduplicated": len(events) == 2 * len(NAMES),
            }
            output.write_text(json.dumps(result, indent=2))
            if len(active) != len(NAMES) or len(events) != 2 * len(NAMES):
                raise ValueError("unexpected notification counts")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    if options.output.exists():
        raise FileExistsError("fresh report required")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        try:
            exercise(options.bin.resolve(), root, options.output)
        except Exception:
            for log in root.glob("*.log"):
                print(log.read_text()[-1200:])
            raise


if __name__ == "__main__":
    main()
