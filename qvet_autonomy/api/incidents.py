"""Local durable incident transitions. Only bounded categories and timing leave the operation."""

import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def record_alerts(receiver: Path, alerts: dict[str, bool], start: float) -> None:
    with closing(sqlite3.connect(receiver)) as log, log:
        log.execute(
            "CREATE TABLE IF NOT EXISTS events(utc TEXT,category TEXT,status TEXT,latency_ms REAL,reference TEXT)"
        )
        log.execute("BEGIN IMMEDIATE")
        for name, firing in alerts.items():
            last = log.execute(
                "SELECT status,reference FROM events WHERE category=? ORDER BY rowid DESC LIMIT 1",
                (name,),
            ).fetchone()
            if bool(last and last[0] == "firing") != firing:
                log.execute(
                    "INSERT INTO events VALUES(?,?,?,?,?)",
                    (
                        datetime.now(UTC).isoformat(),
                        name,
                        "firing" if firing else "resolved",
                        round((time.monotonic() - start) * 1000, 3),
                        uuid4().hex if firing else last[1],
                    ),
                )
