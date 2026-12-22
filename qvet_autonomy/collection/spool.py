"""A bounded host queue for sealed captures using the existing upload API."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Self
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from qvet_autonomy.api import protection_queue as queue
from qvet_autonomy.api.device_proof import SignedCapture, chunk_commitment
from qvet_autonomy.contracts._base import JsonValue, canonical_json, serialize_value
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1

if TYPE_CHECKING:
    from qvet_autonomy.api.protection import Custody

_SESSION_PATH = "/api/autonomy/v1/captures/sessions"
_MAX_REQUEST_BYTES = 8 * 1024 * 1024
_MAX_CAPTURE_BYTES = 32 * 1024 * 1024
Send = Callable[[str, str, bytes], str]


@dataclass(frozen=True, slots=True)
class SpoolStats:
    queued_captures: int
    queued_bytes: int
    refused_captures: int
    refused_bytes: int
    completed_captures: int
    retained_captures: int
    retained_bytes: int


def _json(value: dict[str, JsonValue]) -> bytes:
    encoded = canonical_json(value).encode("utf-8")
    if len(encoded) > _MAX_REQUEST_BYTES:
        raise ValueError("capture request exceeds the ingest limit")
    return encoded


class CaptureSpool:
    def __init__(self, path: Path, *, byte_limit: int) -> None:
        if type(byte_limit) is not int or not 0 < byte_limit <= 2**40:
            raise ValueError("invalid spool byte limit")
        self.byte_limit = byte_limit
        self._db = sqlite3.connect(path, timeout=5)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = FULL")
        self._db.executescript(
            queue.SCHEMA
            + """
            CREATE TABLE IF NOT EXISTS spool_meta (
                id INTEGER PRIMARY KEY CHECK(id = 1), tenant TEXT, device TEXT,
                through_ns INTEGER, refused INTEGER NOT NULL DEFAULT 0,
                refused_bytes INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0
            );
            INSERT OR IGNORE INTO spool_meta (id) VALUES (1);
            CREATE TABLE IF NOT EXISTS sealed_captures (
                session_id TEXT PRIMARY KEY, observed_from_ns INTEGER NOT NULL UNIQUE,
                envelope_sha256 TEXT NOT NULL, wire_bytes INTEGER NOT NULL,
                next_step INTEGER NOT NULL DEFAULT 0, final_step INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS upload_requests (
                session_id TEXT NOT NULL REFERENCES sealed_captures(session_id) ON DELETE CASCADE,
                step INTEGER NOT NULL, method TEXT NOT NULL, path TEXT NOT NULL,
                payload BLOB NOT NULL, payload_sha256 TEXT NOT NULL,
                PRIMARY KEY(session_id, step)
            );
            CREATE TABLE IF NOT EXISTS custody (
                session_id TEXT PRIMARY KEY REFERENCES sealed_captures(session_id),
                state TEXT NOT NULL, generation TEXT, digest TEXT
            );
        """
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._db.close()

    def stats(self) -> SpoolStats:
        status = self._db.execute("""
            SELECT (SELECT COUNT(*) FROM sealed_captures WHERE next_step <= final_step),
                   (SELECT COALESCE(SUM(wire_bytes), 0) FROM sealed_captures WHERE next_step <= final_step),
                   refused, refused_bytes, completed,
                   (SELECT COUNT(*) FROM sealed_captures WHERE next_step > final_step AND wire_bytes>0),
                   (SELECT COALESCE(SUM(wire_bytes), 0) FROM sealed_captures WHERE next_step > final_step)
            FROM spool_meta WHERE id = 1
        """).fetchone()
        return SpoolStats(*(int(value) for value in status))

    @staticmethod
    def requests_for(
        signed: SignedCapture,
        chunks: tuple[ObservationChunkV1, ...],
        *,
        public_key: str,
    ) -> list[tuple[str, str, bytes]]:
        signed.verify(public_key)
        manifest = signed.manifest
        if not chunks or len(chunks) != len(manifest.chunks):
            raise ValueError("sealed capture is incomplete")
        if (
            sum(
                max(item.uncompressed_size_bytes, item.compressed_size_bytes)
                for item in chunks
            )
            > _MAX_CAPTURE_BYTES
        ):
            raise ValueError("sealed capture exceeds the processing limit")
        ident = manifest.session_id
        path = f"{_SESSION_PATH}/{quote(ident, safe='')}"
        requests = [
            (
                "POST",
                _SESSION_PATH,
                _json(
                    {
                        "session_id": ident,
                        "device_id": manifest.device_id,
                        "expected_chunk_count": len(chunks),
                        "sensor_config_hash": manifest.sensor_config_hash,
                        "firmware_version": manifest.firmware_version,
                        "created_at_ns": manifest.observation_from_ns,
                        "signed_manifest": serialize_value(
                            signed.model_dump(by_alias=True)
                        ),
                    }
                ),
            )
        ]
        previous_sequence = int(manifest.sequence_start) - 1
        previous_time = int(manifest.observation_from_ns)
        for declared, chunk in zip(manifest.chunks, chunks, strict=True):
            if (
                chunk.session_id != ident
                or chunk.chunk_id != declared.chunk_id
                or chunk.sequence_start != previous_sequence + 1
                or chunk.capture_start_ns < previous_time
                or chunk.capture_end_ns > int(manifest.observation_to_ns)
                or chunk.sensor_config_hash != manifest.sensor_config_hash
                or chunk.firmware_version != manifest.firmware_version
                or chunk_commitment(chunk) != declared.sha256
            ):
                raise ValueError("queued chunk does not match its signed commitment")
            previous_sequence = chunk.sequence_end
            previous_time = chunk.capture_end_ns
            requests.append(
                (
                    "PUT",
                    f"{path}/chunks/{quote(chunk.chunk_id, safe='')}",
                    _json(chunk.to_dict()),
                )
            )
        if previous_sequence != int(manifest.sequence_end):
            raise ValueError("sealed capture sequence does not match its final chunk")
        requests.append(
            (
                "POST",
                f"{path}/complete",
                _json({"completed_at_ns": manifest.observation_to_ns}),
            )
        )
        return requests

    def enqueue(
        self,
        signed: SignedCapture,
        chunks: tuple[ObservationChunkV1, ...],
        *,
        public_key: str,
    ) -> bool:
        requests = self.requests_for(signed, chunks, public_key=public_key)
        manifest = signed.manifest
        ident = manifest.session_id
        count = sum(len(payload) for _, _, payload in requests)
        envelope = hashlib.sha256(requests[0][2]).hexdigest()
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            saved = self._db.execute(
                "SELECT tenant, device, through_ns FROM spool_meta WHERE id=1"
            ).fetchone()
            if saved["tenant"] is not None and (saved["tenant"], saved["device"]) != (
                manifest.tenant_id,
                manifest.device_id,
            ):
                raise ValueError("spool belongs to another enrolled device")
            existing = self._db.execute(
                "SELECT envelope_sha256 FROM sealed_captures WHERE session_id = ?",
                (ident,),
            ).fetchone()
            if existing is not None:
                if existing[0] != envelope:
                    raise ValueError("conflicting sealed capture replay")
                return True
            start, end = (
                int(manifest.observation_from_ns),
                int(manifest.observation_to_ns),
            )
            if saved["through_ns"] is not None and start <= saved["through_ns"]:
                raise ValueError("sealed capture is older than the spool watermark")
            stats = self.stats()
            if stats.queued_bytes + stats.retained_bytes + count > self.byte_limit:
                self._db.execute(
                    "UPDATE spool_meta SET refused = refused + 1, refused_bytes = refused_bytes + ? WHERE id=1",
                    (count,),
                )
                return False
            self._db.execute(
                "INSERT INTO sealed_captures VALUES (?, ?, ?, ?, 0, ?)",
                (ident, start, envelope, count, len(requests) - 1),
            )
            self._db.executemany(
                "INSERT INTO upload_requests VALUES (?, ?, ?, ?, ?, ?)",
                (
                    (
                        ident,
                        index,
                        method,
                        resource,
                        payload,
                        hashlib.sha256(payload).hexdigest(),
                    )
                    for index, (method, resource, payload) in enumerate(requests)
                ),
            )
            self._db.execute(
                "UPDATE spool_meta SET tenant = ?, device = ?, through_ns = ? WHERE id=1",
                (manifest.tenant_id, manifest.device_id, end),
            )
        return True

    def retained(self, ident: str) -> list[tuple[str, str, bytes]]:
        rows = self._db.execute(
            """
            SELECT r.*, c.final_step FROM upload_requests r JOIN sealed_captures c
            USING(session_id) WHERE session_id=? AND next_step > final_step ORDER BY step
        """,
            (ident,),
        ).fetchall()
        if not rows or len(rows) != rows[0]["final_step"] + 1:
            raise ValueError("missing retained capture")
        for step, row in enumerate(rows):
            if (
                step != row["step"]
                or hashlib.sha256(row["payload"]).hexdigest() != row["payload_sha256"]
            ):
                raise ValueError("invalid retained request")
        return [(r["method"], r["path"], r["payload"]) for r in rows]

    def replay(self, ident: str, send: Send) -> None:
        """Replay from step zero. No credential, timestamp or payload substitution."""
        for method, path, body in self.retained(ident):
            if send(method, path, body) != ident:
                raise ValueError("replay acknowledgment mismatch")

    def protection(self, ident: str) -> str:
        row = self._db.execute(
            "SELECT state FROM custody WHERE session_id=?", (ident,)
        ).fetchone()
        return str(row[0]) if row else "unknown"

    def protection_metrics(self) -> dict[str, int]:
        result = {
            "reclaimable_bytes": 0,
            "blocked": 0,
            "unknown": 0,
            "pending": 0,
            "reclaimed": 0,
            "verified": 0,
            "reclaimable": 0,
        }
        for (
            state,
            count,
            size,
        ) in self._db.execute("""SELECT coalesce(state,'unknown'),count(*),sum(wire_bytes)
            FROM sealed_captures LEFT JOIN custody USING(session_id)
            WHERE next_step>final_step GROUP BY state"""):
            result[state] = count
            if state == "reclaimable":
                result["reclaimable_bytes"] = size
        return result

    def protect(
        self,
        ident: str,
        custody: Custody,
        *,
        reclaim: bool = False,
        existing: bool = False,
    ) -> int:
        """Retry durable completed requests. Only the local independent verifier authorizes release."""
        if self.protection(ident) == "reclaimed":
            return 0
        requests = self.retained(ident)
        try:
            if existing:
                proof, stored = custody.archive.read_capture(ident)
                if stored != requests:
                    raise ValueError("retained input conflict")
            else:
                proof = custody.protect(ident, requests)
            with self._db:
                self._db.execute(
                    """INSERT INTO custody VALUES(?,?,?,?)
                    ON CONFLICT(session_id) DO UPDATE SET state=excluded.state,
                    generation=excluded.generation,digest=excluded.digest WHERE custody.state!='reclaimed'""",
                    (ident, "verified", proof.generation, proof.digest),
                )
            if not reclaim:
                custody.permit(proof, requests)
                with self._db:
                    self._db.execute(
                        "UPDATE custody SET state='reclaimable' WHERE session_id=? AND state='verified'",
                        (ident,),
                    )
                return 0
            with custody.archive.guard(), self._db:
                self._db.execute("BEGIN IMMEDIATE")
                if self.protection(ident) == "reclaimed":
                    return 0
                custody.permit(proof, self.retained(ident))
                if (
                    self._db.execute(
                        """UPDATE custody SET state='reclaimed'
                    WHERE session_id=? AND generation=? AND digest=? AND state='verified'""",
                        (ident, proof.generation, proof.digest),
                    ).rowcount
                    != 1
                ):
                    raise ValueError("custody changed during reclaim")
                self._db.execute(
                    "DELETE FROM upload_requests WHERE session_id=?", (ident,)
                )
                self._db.execute(
                    "UPDATE sealed_captures SET wire_bytes=0 WHERE session_id=?",
                    (ident,),
                )
                return sum(len(body) for _, _, body in requests)
        except (ValueError, OSError, sqlite3.Error):
            with self._db:
                self._db.execute(
                    "UPDATE custody SET state='blocked' WHERE session_id=? AND state!='reclaimed'",
                    (ident,),
                )
            raise

    def upload_one(self, send: Send, *, custody: Custody | None = None) -> str | None:
        ident = self._upload(send)
        if custody is not None:
            item = queue.claim(self._db, local=True)
            if item:
                try:
                    custody.check_authority()
                except (ValueError, OSError, sqlite3.Error):
                    queue.heartbeat(self._db, "unavailable", 5)
                    item.finish(self._db, "paused")
                    raise
                try:
                    self.protect(item.session, custody)
                except (ValueError, OSError, sqlite3.Error):
                    item.finish(self._db, "review")
                    raise
                item.finish(self._db)
        return ident

    def _upload(self, send: Send) -> str | None:
        """Advance one capture in chronological order after verified acknowledgments."""
        first = self._db.execute(
            "SELECT session_id FROM sealed_captures WHERE next_step <= final_step ORDER BY observed_from_ns LIMIT 1"
        ).fetchone()
        if first is None:
            return None
        ident = str(first[0])
        while True:
            request = self._db.execute(
                """
                SELECT r.method, r.path, r.payload, r.payload_sha256, r.step, c.final_step
                FROM sealed_captures AS c JOIN upload_requests AS r
                  ON c.session_id = r.session_id AND c.next_step = r.step
                WHERE c.session_id = ?
            """,
                (ident,),
            ).fetchone()
            if request is None:
                done = self._db.execute(
                    "SELECT 1 FROM sealed_captures WHERE session_id=? AND next_step > final_step",
                    (ident,),
                ).fetchone()
                if done:
                    return ident
                raise ValueError("incomplete spooled request sequence")
            payload = bytes(request["payload"])
            if hashlib.sha256(payload).hexdigest() != request["payload_sha256"]:
                raise ValueError("spooled request checksum mismatch")
            if send(str(request["method"]), str(request["path"]), payload) != ident:
                raise ValueError("upload acknowledgment refers to a different session")
            with self._db:
                step = int(request["step"])
                if step == request["final_step"]:
                    if self._db.execute(
                        "UPDATE sealed_captures SET next_step = final_step + 1 WHERE session_id = ? AND next_step = ?",
                        (ident, step),
                    ).rowcount:
                        self._db.execute(
                            "UPDATE spool_meta SET completed = completed + 1 WHERE id=1"
                        )
                        self._db.execute(
                            "INSERT INTO custody(session_id,state) VALUES(?,'pending')",
                            (ident,),
                        )
                    return ident
                self._db.execute(
                    "UPDATE sealed_captures SET next_step = next_step + 1 WHERE session_id = ? AND next_step = ?",
                    (ident, step),
                )


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


def _encode_chunk(payload: bytes) -> bytes:
    return gzip.compress(payload, compresslevel=3, mtime=0)


def http_transport(origin: str, credential: str, *, coding: str = "identity") -> Send:
    if coding not in ("identity", "gzip"):
        raise ValueError("unsupported capture encoding")
    parts = urlsplit(origin)
    if (
        not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or not (
            parts.scheme == "https"
            or (parts.scheme, parts.hostname) == ("http", "127.0.0.1")
        )
        or not credential
        or not credential.isascii()
        or any(not 33 <= ord(char) <= 126 for char in credential)
    ):
        raise ValueError("invalid capture origin or device credential")
    opener = build_opener(ProxyHandler({}), _NoRedirect())

    def send(method: str, path: str, payload: bytes) -> str:
        route = urlsplit(path)
        if (
            route.scheme
            or route.netloc
            or route.query
            or route.fragment
            or not (path == _SESSION_PATH or path.startswith(_SESSION_PATH + "/"))
            or method not in ("POST", "PUT")
            or any(segment in (".", "..", "") for segment in path[1:].split("/"))
        ):
            raise ValueError("invalid spooled upload route")
        if len(payload) > _MAX_REQUEST_BYTES:
            raise ValueError("capture request exceeds the ingest limit")
        if method == "PUT" and coding == "gzip":
            encoded = _encode_chunk(payload)
            if len(encoded) < len(payload):
                return transmit(method, path, encoded, original=payload)
        return transmit(method, path, payload)

    def transmit(
        method: str,
        path: str,
        body: bytes,
        *,
        original: bytes | None = None,
    ) -> str:
        nonlocal coding
        request = Request(
            origin.rstrip("/") + path,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {credential}",
                "Content-Type": "application/json",
            },
        )
        if original is not None:
            request.add_header("Content-Encoding", "gzip")
        try:
            with opener.open(request, timeout=10) as response:
                data = response.read(16_385)
        except HTTPError as error:
            error.close()
            accepted = error.headers.get_all("Accept-Encoding", [])
            if (
                original is not None
                and error.code == 415
                and len(accepted) == 1
                and accepted[0].strip().lower() in ("", "identity")
            ):
                # Remember an identity-only server for the rest of this upload.
                coding = "identity"
                return transmit(method, path, original)
            raise OSError(
                f"capture server rejected the upload (HTTP {error.code})"
            ) from error
        if len(data) > 16_384:
            raise ValueError("capture acknowledgment exceeds its size limit")
        reply = json.loads(data)
        if not isinstance(reply, dict) or not isinstance(reply.get("session_id"), str):
            raise TypeError("invalid capture acknowledgment")
        return str(reply["session_id"])

    return send


def _read(path: Path, max_bytes: int = _MAX_REQUEST_BYTES) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("spool input exceeds the request or capture limit")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--limit-bytes", required=True, type=int)
    commands = parser.add_subparsers(dest="action", required=True)
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("manifest", type=Path)
    enqueue.add_argument("public_key")
    enqueue.add_argument("chunks", type=Path, nargs="+")
    upload = commands.add_parser("upload-one")
    upload.add_argument("origin")
    upload.add_argument("--encoding", choices=("identity", "gzip"), default="identity")
    protect = commands.add_parser("protect")
    protect.add_argument("session")
    protect.add_argument("--service-db", type=Path, required=True)
    protect.add_argument("--objects", type=Path, required=True)
    protect.add_argument("--trust", type=Path, required=True)
    protect.add_argument("--key-file", type=Path, required=True)
    protect.add_argument("--reclaim", action="store_true")
    commands.add_parser("status")
    commands.add_parser("protection-status")
    args = parser.parse_args()
    try:
        with CaptureSpool(args.db, byte_limit=args.limit_bytes) as spool:
            if args.action == "enqueue":
                signed = SignedCapture.model_validate_json(_read(args.manifest))
                if len(args.chunks) != len(signed.manifest.chunks):
                    raise ValueError(
                        "provide exactly the signed chunk files in sequence"
                    )
                remaining = _MAX_CAPTURE_BYTES * 2
                chunks: list[ObservationChunkV1] = []
                for path in args.chunks:
                    data = _read(path, min(remaining, _MAX_REQUEST_BYTES))
                    remaining -= len(data)
                    chunks.append(ObservationChunkV1.from_json(data.decode()))
                if not spool.enqueue(signed, tuple(chunks), public_key=args.public_key):
                    parser.exit(1, "Spool full; capture was not queued.\n")
            elif args.action == "protect":
                from qvet_autonomy.api.protection import Custody, Reader, RecoverySet

                archive = RecoverySet(Reader(args.objects, args.key_file), args.trust)
                spool.protect(
                    args.session,
                    Custody(args.service_db, archive),
                    reclaim=args.reclaim,
                )
            elif args.action == "upload-one":
                spool.upload_one(
                    http_transport(
                        args.origin,
                        os.environ.get("QVET_DEVICE_API_TOKEN", ""),
                        coding=args.encoding,
                    )
                )
            print(
                json.dumps(
                    spool.protection_metrics()
                    if args.action == "protection-status"
                    else asdict(spool.stats()),
                    sort_keys=True,
                )
            )
    except (OSError, sqlite3.Error, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
