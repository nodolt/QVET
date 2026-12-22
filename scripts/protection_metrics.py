"""Read-only bounded Autonomy metrics on a private network."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from qvet_autonomy.api.recovery import settings_at
from scripts.protection_worker import health


def metrics(path: Path) -> str:
    data = health(path)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        purchases = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='corridor_purchases'"
        ).fetchone()
        pending = bool(
            purchases
            and db.execute(
                "SELECT 1 FROM corridor_purchases WHERE finalized_slot IS NULL LIMIT 1"
            ).fetchone()
        )
        unknown = db.execute("""SELECT count(*) FROM capture_sessions s LEFT JOIN capture_protection p USING(session_id)
            WHERE s.completed_at_ns IS NOT NULL AND (p.state IS NULL OR p.state!='verified')""").fetchone()[
            0
        ]
    values = {
        "worker_unhealthy": int(data["state"] != "running"),
        "protection_aged": int(int(data["oldest_ms"]) > 30000),
        "coverage_unknown": int(bool(unknown) or data["state"] != "running"),
        "purchase_pending": int(pending),
        "heartbeat_seconds": int(data["beat"]) / 1e9,
        **{
            k: int(data[k])
            for k in ("pending", "oldest_ms", "blocked", "attempts", "unique")
        },
    }
    return "".join(f"qvet_{name} {v}\n" for name, v in values.items())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", type=Path)
    parser.add_argument("--internal", action="store_true")
    opts = parser.parse_args()
    path = settings_at(opts.service).enterprise_database_path

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            if self.path != "/metrics":
                self.send_error(404)
                return
            try:
                body = metrics(path).encode()
            except sqlite3.Error:
                self.send_error(503)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(
        ("0.0.0.0" if opts.internal else "127.0.0.1", 9408), Handler
    ) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
