"""SQLite scheduling shared by service outbox and local maintenance spool."""

from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS protection_barrier(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), request TEXT NOT NULL, held TEXT);
CREATE TABLE IF NOT EXISTS protection_retry(
    session_id TEXT PRIMARY KEY, attempts INTEGER NOT NULL,
    due INTEGER NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS protection_health(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), beat INTEGER NOT NULL,
    reason TEXT NOT NULL, resume INTEGER NOT NULL);
"""
NS = 1_000_000_000


@dataclass(frozen=True)
class Claim:
    session: str
    attempt: int

    def finish(self, db: sqlite3.Connection, reason: str = "done") -> None:
        delay = 0 if reason == "done" else min(60, 2 ** min(6, self.attempt - 1))
        with db:
            db.execute(
                "UPDATE protection_retry SET due=?,reason=? WHERE session_id=? AND attempts=?",
                (time.time_ns() + delay * NS, reason, self.session, self.attempt),
            )


def require_hold(db: sqlite3.Connection) -> None:
    """Ask the privileged worker for a fresh interlock before an irreversible change."""
    if db.in_transaction:
        raise ValueError("request interlock before opening a transaction")
    nonce = secrets.token_hex(16)
    with db:
        db.execute(
            "INSERT OR REPLACE INTO protection_barrier VALUES(1,?,NULL)", (nonce,)
        )
    until = time.monotonic() + 4
    while time.monotonic() < until:
        if db.execute(
            "SELECT 1 FROM protection_barrier WHERE request=? AND held=request",
            (nonce,),
        ).fetchone():
            return
        time.sleep(0.05)
    raise TimeoutError("independent hold unavailable")


def paused(db: sqlite3.Connection) -> bool:
    return bool(
        db.execute(
            "SELECT 1 FROM protection_health WHERE resume>?", (time.time_ns(),)
        ).fetchone()
    )


def heartbeat(db: sqlite3.Connection, reason: str = "", delay: int = 0) -> None:
    now = time.time_ns()
    with db:
        db.execute(
            """INSERT INTO protection_health VALUES(1,?,?,?)
        ON CONFLICT(singleton) DO UPDATE SET beat=excluded.beat,reason=excluded.reason,resume=excluded.resume
        WHERE protection_health.resume<=excluded.beat OR excluded.resume>protection_health.resume""",
            (now, reason, now + delay * NS),
        )


def claim(db: sqlite3.Connection, *, local: bool = False) -> Claim | None:
    # Age retries alongside fresh arrivals. A continuous stream must not starve either.
    source = "custody" if local else "capture_protection"
    predicate = (
        "c.state IN ('pending','blocked','verified')" if local else "c.state='pending'"
    )
    order = (
        "coalesce(r.attempts,0),c.rowid"
        if local
        else "coalesce(r.due,c.accepted_ns),c.accepted_ns,c.session_id"
    )
    with db:
        db.execute("BEGIN IMMEDIATE")
        if paused(db):
            return None
        now = time.time_ns()
        row = db.execute(
            f"""SELECT c.session_id,coalesce(r.attempts,0)+1
            FROM {source} c LEFT JOIN protection_retry r USING(session_id)
            WHERE {predicate} AND (r.due IS NULL OR r.due<=?)
            ORDER BY {order} LIMIT 1""",
            (now,),
        ).fetchone()
        if not row:
            return None
        db.execute(
            """INSERT OR REPLACE INTO protection_retry VALUES(?,?,?,'leased')""",
            (row[0], row[1], now + 60 * NS),
        )
        return Claim(str(row[0]), int(row[1]))
