"""Supervised local outbox processor and offline operator commands."""

from __future__ import annotations

import argparse
import json
import signal
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Event

from qvet_autonomy.api.protection import Custody, Reader, RecoverySet, Renewal
from qvet_autonomy.api.recovery import settings_at


def health(service: Path) -> dict[str, int | str]:
    with closing(
        sqlite3.connect(service.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        status = db.execute(
            "SELECT beat,reason,resume FROM protection_health"
        ).fetchone()
        pending, oldest, blocked, attempts, unique = db.execute("""
            SELECT count(*) FILTER(WHERE state='pending'),min(accepted_ns) FILTER(WHERE state='pending'),
            count(*) FILTER(WHERE state='pending' AND reason='review'),coalesce(sum(attempts),0),count(attempts)
            FROM capture_protection LEFT JOIN protection_retry USING(session_id)""").fetchone()
        now = time.time_ns()
        return {
            "state": (status[1] or "running")
            if status and 0 <= now - status[0] < 10**10
            else "stale",
            "beat": status[0] if status else 0,
            "resume": status[2] if status else 0,
            "pending": pending,
            "oldest_ms": (now - oldest) // 10**6 if oldest else 0,
            "blocked": blocked,
            "attempts": attempts,
            "unique": unique,
        }


def serve(
    custody: Custody,
    captures: Path,
    stop: Event,
    limit: int,
    *,
    stop_file: Path | None = None,
) -> None:
    while not stop.is_set() and not (stop_file and stop_file.exists()):
        try:
            count = custody.drain(captures, limit=limit)
        except (OSError, ValueError, sqlite3.Error) as error:
            print(
                json.dumps({"state": "unavailable", "category": type(error).__name__}),
                flush=True,
            )
            stop.wait(3)
            continue
        if count < limit:
            stop.wait(0.25)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("serve", "health", "once", "hold", "renew", "preflight", "export"),
    )
    parser.add_argument("service", type=Path)
    parser.add_argument("--objects", type=Path)
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--trust", type=Path)
    parser.add_argument("--decision", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--stop-file", type=Path)
    parser.add_argument("--limit", type=int, default=8)
    args = parser.parse_args()
    live = settings_at(args.service)
    if args.action == "health":
        result = health(live.enterprise_database_path)
        print(json.dumps(result))
        raise SystemExit(0 if result["state"] == "running" else 1)
    if not all((args.objects, args.key_file, args.trust)) or not 1 <= args.limit <= 256:
        parser.error("supply storage, trust and key paths and a batch size of 1 to 256")
    archive = RecoverySet(Reader(args.objects, args.key_file), args.trust)
    if args.action == "hold":
        deleted = json.loads(args.decision.read_bytes()) if args.decision else []
        if not isinstance(deleted, list) or not all(
            isinstance(s, str) and s for s in deleted
        ):
            parser.error("deletion list required")
        archive.hold(deleted=frozenset(deleted))
        return
    if args.action in ("renew", "preflight", "export"):
        if not args.decision:
            parser.error("independent decision required")
        decision = Renewal.model_validate_json(args.decision.read_bytes())
        if args.action == "renew":
            archive.reauthorize(decision)
        elif args.action == "export":
            if not args.destination:
                parser.error("fresh destination required")
            archive.export(args.destination, decision)
        else:
            archive.preflight(decision)
        return
    custody = Custody(live.enterprise_database_path, archive)
    if args.action == "once":
        custody.drain(live.capture_root, limit=args.limit)
        print(json.dumps(health(custody.service)))
        return
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    serve(custody, live.capture_root, stop, args.limit, stop_file=args.stop_file)


if __name__ == "__main__":
    main()
