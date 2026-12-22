"""Read-only pilot exporter and durable local incident receiver. No network listener."""

from __future__ import annotations

import argparse
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from qvet_autonomy.api.incidents import record_alerts
from qvet_autonomy.api.recovery import DATABASES
from scripts.pilot_backup import command


def metrics(service: Path, trust: Path) -> dict[str, float]:
    path = service / DATABASES[0]
    now = time.time()
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        result: dict[str, float] = {}
        buckets = (0.25, 0.5, 1, 2, 5, 10)
        latency_count = 0
        total = 0.0
        cumulative = {b: 0 for b in buckets}
        oldest = now
        ready = failed = retries = 0
        for status, received, published, attempts in db.execute("""
            SELECT s.status,MAX(c.received_at_ns),s.processed_at_ns,p.attempts
            FROM capture_sessions s JOIN capture_chunks c USING(session_id)
            LEFT JOIN capture_processing p USING(session_id) GROUP BY s.session_id"""):
            if status in ("READY", "PROCESSING"):
                oldest = min(oldest, received / 1e9)
            if status == "PUBLISHED":
                value = max(0.0, (published - received) / 1e9)
                total += value
                latency_count += 1
                for limit in buckets:
                    cumulative[limit] += value <= limit
            ready += status == "READY"
            failed += status == "FAILED"
            retries += max(0, (attempts or 0) - 1)
        pending = 0
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='corridor_purchase_checks'"
        ).fetchone():
            pending = db.execute(
                "SELECT COUNT(*) FROM corridor_purchase_checks WHERE state IN ('PENDING','CONFIRMED','REVIEW')"
            ).fetchone()[0]
        protection = db.execute("""SELECT count(*),min(accepted_ns) FROM capture_protection
            WHERE state='pending'""").fetchone()
        result.update(
            protection_pending=protection[0],
            oldest_unprotected_seconds=max(0.0, now - protection[1] / 1e9)
            if protection[1]
            else 0.0,
            verified_captures=db.execute(
                "SELECT COUNT(*) FROM capture_protection WHERE state='verified'"
            ).fetchone()[0],
        )
    for bound in buckets:
        result[f'publication_seconds_bucket{{le="{bound}"}}'] = cumulative[bound]
    result['publication_seconds_bucket{le="+Inf"}'] = latency_count

    def age(p: Path) -> float:
        return max(0, now - p.stat().st_mtime) if p.is_file() else -1

    result.update(
        ready=ready,
        oldest_seconds=now - oldest,
        worker_age_seconds=age(service / "heartbeat"),
        retries=retries,
        failed=failed,
        reconciliation_pending=pending,
        publication_seconds_count=latency_count,
        publication_seconds_sum=total,
        backup_age_seconds=age(trust / "latest"),
        unresolved_acknowledgements=int((trust / "unresolved").read_text())
        if (trust / "unresolved").exists()
        else -1,
    )
    return result


def render(values: dict[str, float]) -> str:
    return (
        "# HELP qvet_publication_seconds Last durable chunk to tile publication timestamp.\n# TYPE qvet_publication_seconds histogram\n"
        + "".join(f"qvet_{name} {value}\n" for name, value in values.items())
    )


def observe(
    service: Path,
    sink: Path,
    trust: Path,
    receiver: Path,
    *,
    backup_limit: float,
    stall_limit: float = 1.0,
) -> dict[str, float]:
    """One private receiver file is the delivery journal and deduplication state."""
    start = time.monotonic()
    values = metrics(service, trust)
    bad = False
    if values["backup_age_seconds"] >= 0:
        try:
            command("verify", service, sink, trust)
        except (ValueError, OSError, sqlite3.Error, KeyError):
            bad = True
    worker = values["worker_age_seconds"]
    alerts = {
        "worker_stall": (worker < 0 or worker > stall_limit)
        and values["oldest_seconds"] > stall_limit,
        "worker_absent": worker < 0 or worker > stall_limit,
        "backup_stale": not 0 <= values["backup_age_seconds"] <= backup_limit,
        "integrity_failure": bad,
        "purchase_pending": values["reconciliation_pending"] > 0,
        "acknowledgements": values["unresolved_acknowledgements"] != 0,
    }
    record_alerts(receiver, alerts, start)
    return values


def main() -> None:
    """One scrape from a private host task. Repeated calls reuse receiver state."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("service", "sink", "trust", "receiver"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--backup-limit-seconds", type=int, required=True)
    args = parser.parse_args()
    if args.backup_limit_seconds < 1:
        parser.error("supply a positive backup limit")
    print(
        render(
            observe(
                args.service,
                args.sink,
                args.trust,
                args.receiver,
                backup_limit=args.backup_limit_seconds,
            )
        ),
        end="",
    )


if __name__ == "__main__":
    main()
