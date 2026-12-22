"""Local independent custody for signed uploads and coherent service generations.

Keep the operator's current grant, witness database and encryption key outside
both failure domains. The normal HTTP service never holds the recovery key.
"""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict, Field

from qvet_autonomy.api import protection_queue as queue
from qvet_autonomy.api.app import ApiSettings
from qvet_autonomy.api.device_proof import Digest, SignedCapture
from qvet_autonomy.api.recovery import authority, restore, snapshot
from qvet_autonomy.collection.spool import CaptureSpool, Send
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1

MAX_BYTES = 128 * 1024**2
Requests = list[tuple[str, str, bytes]]


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _encode(obj: object) -> bytes:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True).encode()


def _read(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES + 64:
        raise ValueError("missing or oversized protected object")
    return path.read_bytes()


class Grant(BaseModel):
    """Latest external operator decision. Never load this from a generation."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    generation: Digest
    storage: Digest
    access: Digest
    restrictions: Digest | None = None
    history: tuple[Digest, ...]
    devices: tuple[Digest, ...]
    review: bool = False
    checkpoint: tuple[str, int, Digest] | None
    deleted: frozenset[str]
    valid_until_ns: int = Field(gt=0)
    retain_until_ns: int = Field(gt=0)
    minimum_remaining_ns: int = Field(gt=0)
    allow_reclaim: bool


class Renewal(BaseModel):
    """Independent records supplied by an authorized operator over a private channel."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    serial: int = Field(gt=0)
    control: Digest
    generation: Digest
    access: Digest
    history: tuple[Digest, ...]
    checkpoint: tuple[str, int, Digest] | None
    deleted: frozenset[str]
    inventory: Digest
    issued_ns: int
    until_ns: int
    approval: Digest


@dataclass(frozen=True)
class Reader:
    objects: Path
    key_file: Path

    def read(self, ident: str, context: bytes) -> bytes:
        if not ident.isalnum() or len(ident) != 64:
            raise ValueError("invalid object reference")
        value = _read(self.objects / ident)
        if len(value) < 28:
            raise ValueError("truncated protected object")
        try:
            data = AESGCM(_read(self.key_file)).decrypt(value[:12], value[12:], context)
        except InvalidTag as exc:
            raise ValueError("protected object authentication failed") from exc
        if _digest(context + data) != ident:
            raise ValueError("substituted protected object")
        return data


@dataclass(frozen=True)
class AppendOnly:
    reader: Reader

    def put(self, context: bytes, data: bytes) -> str:
        if len(data) > MAX_BYTES:
            raise ValueError("protection object too large")
        ident = _digest(context + data)
        target = self.reader.objects / ident
        if not target.exists():
            nonce = os.urandom(12)
            encrypted = AESGCM(_read(self.reader.key_file)).encrypt(
                nonce, data, context
            )
            with TemporaryDirectory(dir=self.reader.objects) as folder:
                temp = Path(folder) / "pending"
                with temp.open("xb") as stream:
                    stream.write(nonce + encrypted)
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    os.link(temp, target)
                except FileExistsError:
                    if not target.is_file():
                        raise
        if self.reader.read(ident, context) != data:
            raise ValueError("protection readback mismatch")
        return ident


def _history(path: Path) -> tuple[str, ...]:
    """External per-intent pins. Never rotate away a finalized payment."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='corridor_purchases'"
        ).fetchone():
            return ()
        if db.execute(
            "SELECT 1 FROM corridor_purchases WHERE finalized_slot IS NULL LIMIT 1"
        ).fetchone():
            raise ValueError("purchase pending review")
        return tuple(
            _digest(_encode(row))
            for row in db.execute(
                "SELECT * FROM corridor_purchases ORDER BY purchase_id"
            )
        )


def _base(storage: str, retention: int) -> bytes:
    return _encode(["qvet.snapshot/1", storage, retention])


@dataclass(frozen=True)
class Receipt:
    generation: str
    digest: str
    session: str
    tenant: str
    device: str
    epoch: int
    manifest: str

    def context(self, g: Grant) -> bytes:
        return _encode(
            [
                "qvet.capture/1",
                g.storage,
                g.retain_until_ns,
                self.generation,
                self.tenant,
                self.device,
                self.epoch,
                self.session,
                self.manifest,
            ]
        )


def _pack(requests: Requests) -> bytes:
    return _encode([(method, path, body.decode()) for method, path, body in requests])


def _signed(requests: Requests) -> SignedCapture:
    if len(requests) < 3 or len(requests) > 258:
        raise ValueError("invalid capture length")
    return SignedCapture.model_validate(json.loads(requests[0][2])["signed_manifest"])


def _validate(requests: Requests, key: str) -> SignedCapture:
    signed = _signed(requests)
    chunks = tuple(
        ObservationChunkV1.from_json(body.decode()) for _, _, body in requests[1:-1]
    )
    if requests != CaptureSpool.requests_for(signed, chunks, public_key=key):
        raise ValueError("noncanonical capture")
    return signed


@dataclass(frozen=True)
class RecoverySet:
    reader: Reader
    trust: Path

    def _latest(self, db: sqlite3.Connection) -> tuple[int, Grant]:
        row = db.execute(
            "SELECT rowid,document FROM controls ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if not row:
            raise ValueError("missing current authority")
        return int(row[0]), Grant.model_validate_json(row[1])

    def grant(self) -> Grant:
        with closing(self.db()) as db:
            _, grant = self._latest(db)
        if time.time_ns() >= min(grant.valid_until_ns, grant.retain_until_ns):
            raise ValueError("expired authority")
        return grant

    @contextmanager
    def guard(self) -> Iterator[None]:
        """Serialize promotion and device transactions with operator policy updates."""
        with closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield

    def hold(self, *, deleted: frozenset[str] = frozenset()) -> None:
        """Operator interlock before an access, deletion or purchase change."""
        with closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, g = self._latest(db)
            updated = g.model_copy(
                update={
                    "review": True,
                    "deleted": g.deleted | deleted,
                    "allow_reclaim": False,
                }
            )
            db.execute(
                "INSERT INTO controls(document) VALUES(?)", (updated.model_dump_json(),)
            )

    def _inventory(self, db: sqlite3.Connection, g: Grant) -> str:
        rows = db.execute(
            "SELECT * FROM expectations WHERE generation=? ORDER BY session",
            (g.generation,),
        ).fetchall()
        if any(row[8] != "verified" for row in rows):
            raise ValueError("unresolved protection")
        return _digest(_encode(rows))

    def reauthorize(self, decision: Renewal) -> Grant:
        """Privileged, fresh external decision only. Never accept service or backup defaults."""
        with closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            seq, g = self._latest(db)
            now = time.time_ns()
            if (
                g.review
                or not g.valid_until_ns
                <= decision.issued_ns
                <= now
                < decision.until_ns
                <= g.retain_until_ns
                or now - decision.issued_ns > 300_000_000_000
            ):
                raise ValueError("review or invalid renewal interval")
            if (
                seq,
                _digest(g.model_dump_json().encode()),
                g.generation,
                g.access,
                g.history,
                g.checkpoint,
                g.deleted,
                self._inventory(db, g),
            ) != (
                decision.serial,
                decision.control,
                decision.generation,
                decision.access,
                decision.history,
                decision.checkpoint,
                decision.deleted,
                decision.inventory,
            ):
                raise ValueError("stale or conflicting authority")
            self.generation(g)
            for (session,) in db.execute(
                "SELECT session FROM expectations WHERE generation=?", (g.generation,)
            ):
                self._read_capture(session, g)
            if time.time_ns() >= decision.until_ns:
                raise ValueError("decision expired during readback")
            updated = g.model_copy(update={"valid_until_ns": decision.until_ns})
            db.execute(
                "CREATE TABLE IF NOT EXISTS renewals(serial INTEGER PRIMARY KEY,decision TEXT NOT NULL, applied_ns INTEGER NOT NULL)"
            )
            db.execute(
                "INSERT INTO renewals VALUES(?,?,?)",
                (seq, decision.model_dump_json(), time.time_ns()),
            )
            db.execute(
                "INSERT INTO controls(document) VALUES(?)", (updated.model_dump_json(),)
            )
            return updated

    def export(self, destination: Path, decision: Renewal) -> None:
        """Transfer immutable encrypted objects only. Independent controls travel separately."""
        self.preflight(decision)
        with self.guard(), TemporaryDirectory(dir=destination.parent) as folder:
            g = self.grant()
            if g.generation != decision.generation or g.review or destination.exists():
                raise ValueError("changed generation or occupied destination")
            stage = Path(folder) / "objects"
            stage.mkdir(mode=0o700)
            members = {"identity", g.generation}
            members.update(self.read_capture(name)[0].digest for name in self.pending())
            for name in members:
                with (stage / name).open("xb") as output:
                    output.write(_read(self.reader.objects / name))
            verifier = RecoverySet(Reader(stage, self.reader.key_file), self.trust)
            verifier.generation(g)
            for session in verifier.pending():
                verifier.read_capture(session)
            if self.grant() != g:
                raise ValueError("control changed")
            stage.rename(destination)

    def preflight(self, decision: Renewal) -> None:
        """Verify a transferred set against a separately supplied current inventory."""
        with closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            seq, g = self._latest(db)
            if (
                time.time_ns() - decision.issued_ns > 300_000_000_000
                or g.review
                or not decision.issued_ns
                <= time.time_ns()
                < min(g.valid_until_ns, g.retain_until_ns, decision.until_ns)
            ):
                raise ValueError("inactive import")
            if (
                seq,
                _digest(g.model_dump_json().encode()),
                g.generation,
                g.access,
                g.history,
                g.checkpoint,
                g.deleted,
                self._inventory(db, g),
            ) != (
                decision.serial,
                decision.control,
                decision.generation,
                decision.access,
                decision.history,
                decision.checkpoint,
                decision.deleted,
                decision.inventory,
            ):
                raise ValueError("import pin mismatch")
            with TemporaryDirectory(dir=self.trust) as folder:
                self._restore(Path(folder) / "verify")

    def coverage(self) -> dict[str, int]:
        entries = self.pending()
        verified = sum(state == "verified" for state in entries.values())
        return {
            "witnessed": len(entries),
            "verified": verified,
            "unresolved": len(entries) - verified,
            "unwitnessed": -1,
        }

    def storage(self, g: Grant) -> None:
        if _digest(_read(self.reader.objects / "identity")) != g.storage:
            raise ValueError("wrong storage")

    def db(self) -> sqlite3.Connection:
        return sqlite3.connect(
            (self.trust / "witness.db").resolve().as_uri() + "?mode=rw", uri=True
        )

    def generation(self, g: Grant) -> bytes:
        self.storage(g)
        return self.reader.read(g.generation, _base(g.storage, g.retain_until_ns))

    def restore_to(self, destination: Path) -> ApiSettings:
        from qvet_autonomy.api.incidents import record_alerts

        start = time.monotonic()
        try:
            with self.guard():
                settings = self._restore(destination)
        except (ValueError, OSError, sqlite3.Error, KeyError, TypeError):
            record_alerts(
                self.trust / "incidents.db", {"protection_restore": True}, start
            )
            raise
        record_alerts(self.trust / "incidents.db", {"protection_restore": False}, start)
        return settings

    def _restore(self, destination: Path) -> ApiSettings:
        g = self.grant()
        if g.review:
            raise ValueError("current authority requires review")
        for session in self.pending():
            self.read_capture(session)
        obj = json.loads(self.generation(g))
        with TemporaryDirectory(dir=destination.parent) as temp:
            root = Path(temp).resolve()
            for name, value in obj["files"].items():
                path = (root / name).resolve()
                if not path.is_relative_to(root) or path == root:
                    raise ValueError("invalid generation member")
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open("xb") as stream:
                    stream.write(base64.b64decode(value, validate=True))
            if _history(root / "enterprise.sqlite3") != g.history or self.grant() != g:
                raise ValueError("authority or paid history changed during restore")
            return restore(
                root,
                destination,
                obj["pin"],
                current_authority=g.access,
                checkpoint=g.checkpoint,
                deleted_sessions=g.deleted,
                serving_until_ns=min(g.valid_until_ns, g.retain_until_ns),
            )

    def pending(self) -> dict[str, str]:
        g = self.grant()
        with closing(self.db()) as db:
            return {
                str(s): str(state)
                for s, state in db.execute(
                    "SELECT session,state FROM expectations WHERE generation=?",
                    (g.generation,),
                )
            }

    def read_capture(self, session: str) -> tuple[Receipt, Requests]:
        return self._read_capture(session, self.grant())

    def _read_capture(self, session: str, g: Grant) -> tuple[Receipt, Requests]:
        if g.review or session in g.deleted:
            raise ValueError("deletion hold")
        with closing(self.db()) as db:
            row = db.execute(
                """SELECT generation,digest,session,tenant,device,epoch,manifest,public_key
                FROM expectations WHERE generation=? AND session=? AND state='verified'""",
                (g.generation, session),
            ).fetchone()
        if not row:
            raise ValueError("unresolved protection")
        self.storage(g)
        receipt = Receipt(*row[:7])
        raw = self.reader.read(receipt.digest, receipt.context(g))
        requests = [(str(m), str(p), b.encode()) for m, p, b in json.loads(raw)]
        signed = _validate(requests, row[7])
        manifest = signed.manifest
        if (
            manifest.tenant_id,
            manifest.device_id,
            manifest.key_epoch,
            manifest.session_id,
            signed.sha256,
        ) != (
            receipt.tenant,
            receipt.device,
            receipt.epoch,
            receipt.session,
            receipt.manifest,
        ):
            raise ValueError("capture identity mismatch")
        return receipt, requests

    def replay(self, session: str, send: Send) -> None:
        receipt, requests = self.read_capture(session)
        for method, path, body in requests:
            g = self.grant()
            if g.review or session in g.deleted or g.generation != receipt.generation:
                raise ValueError("replay authority changed")
            if send(method, path, body) != session:
                raise ValueError("replay acknowledgement mismatch")


def rotate(
    live: ApiSettings,
    archive: RecoverySet,
    *,
    checkpoint: tuple[str, int, str] | None,
    retain_until_ns: int,
    valid_until_ns: int,
    minimum_remaining_ns: int,
    allow_reclaim: bool,
    deleted: frozenset[str],
) -> Grant:
    """Operator-only provisioning and rotation. Never replace or prune a previous object."""
    trust = archive.trust
    reader = archive.reader
    if (
        retain_until_ns <= time.time_ns() + minimum_remaining_ns
        or valid_until_ns <= time.time_ns()
    ):
        raise ValueError("invalid retention")
    old = None
    if (trust / "witness.db").exists():
        old = archive.grant()
        if not deleted.issuperset(old.deleted):
            raise ValueError("deletion rollback")
        if old.retain_until_ns > retain_until_ns:
            raise ValueError("retention rollback")
        if old.checkpoint and (
            not checkpoint
            or old.checkpoint[0] != checkpoint[0]
            or old.checkpoint[1] > checkpoint[1]
            or (old.checkpoint[1] == checkpoint[1] and old.checkpoint != checkpoint)
        ):
            raise ValueError("checkpoint rollback")
    storage = _digest(_read(reader.objects / "identity"))
    with TemporaryDirectory(dir=trust) as folder:
        work = Path(folder).resolve()
        root = work / "snapshot"
        pin = snapshot(live, root)
        if pin.size_bytes > MAX_BYTES * 3 // 4:
            raise ValueError("oversized generation")
        access = authority(live.enterprise_database_path)
        restore(
            root,
            work / "check",
            pin.sha256,
            current_authority=access,
            deleted_sessions=deleted,
            checkpoint=checkpoint,
        )
        with closing(sqlite3.connect(root / "enterprise.sqlite3")) as db:
            keys = db.execute(
                """SELECT d.tenant_id,k.device_id,k.epoch,k.public_key FROM device_signing_keys k JOIN devices d USING(device_id) WHERE k.revoked_at_ns IS NULL"""
            ).fetchall()
        history = _history(root / "enterprise.sqlite3")
        if old and not set(old.history).issubset(history):
            raise ValueError("paid history rollback")
        members = {
            p.relative_to(root).as_posix(): base64.b64encode(p.read_bytes()).decode()
            for p in root.rglob("*")
            if p.is_file()
        }
        generation = AppendOnly(reader).put(
            _base(storage, retain_until_ns),
            _encode({"pin": pin.sha256, "keys": keys, "files": members}),
        )
        g = Grant(
            generation=generation,
            storage=storage,
            access=access,
            restrictions=authority(root / "enterprise.sqlite3", restrictions=True),
            history=history,
            devices=tuple(_digest(_encode(row)) for row in keys),
            checkpoint=checkpoint,
            deleted=deleted,
            valid_until_ns=valid_until_ns,
            retain_until_ns=retain_until_ns,
            minimum_remaining_ns=minimum_remaining_ns,
            allow_reclaim=allow_reclaim,
        )
        with closing(sqlite3.connect(trust / "witness.db")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS controls(document TEXT NOT NULL)")
            current = db.execute(
                "SELECT document FROM controls ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if (Grant.model_validate_json(current[0]) if current else None) != old:
                raise ValueError("rotation raced a newer generation")
            db.execute("""CREATE TABLE IF NOT EXISTS expectations(
                generation TEXT,session TEXT,tenant TEXT,device TEXT,epoch INTEGER,manifest TEXT,
                public_key TEXT,digest TEXT,state TEXT,created_ns INTEGER,PRIMARY KEY(generation,session))""")
            uncovered = (
                db.execute(
                    """SELECT session,manifest FROM expectations
                 WHERE generation=?""",
                    (old.generation,),
                ).fetchall()
                if old
                else []
            )
            with closing(sqlite3.connect(root / "enterprise.sqlite3")) as copy:
                for session, manifest in uncovered:
                    if not copy.execute(
                        "SELECT 1 FROM capture_protection WHERE session_id=? AND manifest=?",
                        (session, manifest),
                    ).fetchone():
                        raise ValueError("rotation drops acknowledged capture")
            db.execute(
                "INSERT INTO controls(document) VALUES(?)", (g.model_dump_json(),)
            )
        return g


@dataclass(frozen=True)
class Custody:
    """Trusted local verifier. No key or device cleanup capability enters an HTTP response."""

    service: Path
    archive: RecoverySet

    def _identity(self, session: str) -> tuple[str, str, int, str, str]:
        with closing(
            sqlite3.connect(self.service.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            row = db.execute(
                """SELECT s.tenant_id,s.device_id,k.epoch,p.manifest,k.public_key
                FROM capture_protection p JOIN capture_sessions s USING(session_id)
                JOIN capture_attestations a USING(session_id)
                JOIN device_signing_keys k ON k.device_id=s.device_id AND k.epoch=a.epoch
                WHERE p.session_id=? AND k.revoked_at_ns IS NULL AND s.completed_at_ns IS NOT NULL""",
                (session,),
            ).fetchone()
        if not row:
            raise ValueError("capture not eligible for protection")
        return str(row[0]), str(row[1]), int(row[2]), str(row[3]), str(row[4])

    def check_authority(self) -> Grant:
        g = self.archive.grant()
        if (
            g.review
            or not g.restrictions
            or authority(self.service, restrictions=True) != g.restrictions
            or _history(self.service) != g.history
        ):
            raise ValueError("authority review required")
        return g

    def drain(self, capture_root: Path, *, limit: int = 16) -> int:
        """A persistent lease per row. Pause the whole scope on shared failures."""
        if not 1 <= limit <= 256:
            raise ValueError("invalid outbox batch")
        count = 0
        with closing(
            sqlite3.connect(self.service.resolve().as_uri() + "?mode=rw", uri=True)
        ) as db:
            barrier = db.execute(
                "SELECT request FROM protection_barrier WHERE held IS NULL"
            ).fetchone()
            if barrier:
                self.archive.hold()
                with db:
                    db.execute(
                        "UPDATE protection_barrier SET held=request WHERE request=?",
                        barrier,
                    )
                queue.heartbeat(db, "held", 3)
                return 0
            if queue.paused(db):
                return 0
            try:
                g = self.check_authority()
                queue.heartbeat(db)
                for _ in range(limit):
                    item = queue.claim(db)
                    if not item:
                        break
                    try:
                        if self.archive.grant() != g:
                            raise ValueError("authority changed")
                        self.recover_pending(capture_root, item.session)
                    except (ValueError, KeyError, TypeError) as exc:
                        item.finish(db, "paused")
                        if self.check_authority() != g:
                            raise ValueError("authority changed") from exc
                        self.archive.generation(g)
                        item.finish(db, "review")
                    except (OSError, sqlite3.Error):
                        item.finish(db, "paused")
                        raise
                    else:
                        item.finish(db)
                        count += 1
                if not count:
                    self.archive.generation(g)
                self._respond(db, limit, capture_root)
            except (OSError, ValueError, sqlite3.Error):
                queue.heartbeat(db, "unavailable", 3)
                raise
        return count

    def _respond(self, db: sqlite3.Connection, limit: int, capture_root: Path) -> None:
        rows = db.execute(
            """SELECT c.session_id,c.requested,p.manifest,p.generation FROM protection_checks c
            JOIN capture_protection p USING(session_id)
            WHERE checked IS NULL ORDER BY requested LIMIT ?""",
            (limit,),
        ).fetchall()
        for session, requested, manifest, prior in rows:
            if prior != self.archive.grant().generation:
                self.recover_pending(capture_root, session)
            with self.archive.guard(), db:
                g = self.check_authority()
                self.archive.generation(g)
                proof, _ = self.archive.read_capture(session)
                tenant, device, epoch, current, key = self._identity(session)
                if (
                    (proof.manifest, proof.tenant, proof.device, proof.epoch)
                    != (manifest, tenant, device, epoch)
                    or current != manifest
                    or _digest(_encode([tenant, device, epoch, key])) not in g.devices
                ):
                    raise ValueError("conflicting request")
                for other in self.archive.pending():
                    if other != session:
                        self.archive.read_capture(other)
                if self.archive.grant() != g or self.archive.coverage()["unresolved"]:
                    raise ValueError("incomplete recovery chain")
                db.execute(
                    """UPDATE protection_checks SET checked=?,receipt=?,expires=?
                    WHERE session_id=? AND requested=?""",
                    (
                        time.time_ns(),
                        proof.digest,
                        min(g.valid_until_ns, g.retain_until_ns),
                        session,
                        requested,
                    ),
                )

    def recover_pending(self, capture_root: Path, session: str) -> Receipt:
        """Resume an acknowledged handoff directly from persisted service inputs."""
        from qvet_autonomy.api.store import EnterpriseStore

        tenant, _, _, _, key = self._identity(session)
        with EnterpriseStore(self.service, capture_root) as db:
            item = db.capture_session(tenant, session)
            evidence = db.capture_attestation(tenant, session)
            if evidence is None:
                raise ValueError("missing signed source")
            requests = CaptureSpool.requests_for(
                evidence[0], tuple(db.iter_capture_chunks(item)), public_key=key
            )
        return self.protect(session, requests)

    def protect(self, session: str, requests: Requests) -> Receipt:
        archive = self.archive
        g = self.check_authority()
        tenant, device, epoch, manifest, key = self._identity(session)
        if (
            g.review
            or session in g.deleted
            or _digest(_encode([tenant, device, epoch, key])) not in g.devices
            or _validate(requests, key).sha256 != manifest
        ):
            raise ValueError("ineligible or conflicting capture")
        unsealed = Receipt(g.generation, "", session, tenant, device, epoch, manifest)
        raw = _pack(requests)
        context = unsealed.context(g)
        expected = _digest(context + raw)
        with closing(archive.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if archive.grant() != g:
                raise ValueError("generation changed before witness")
            db.execute(
                """INSERT OR IGNORE INTO expectations VALUES(?,?,?,?,?,?,?,?,'pending',?)""",
                (
                    g.generation,
                    session,
                    tenant,
                    device,
                    epoch,
                    manifest,
                    key,
                    expected,
                    time.time_ns(),
                ),
            )
            if db.execute(
                "SELECT digest FROM expectations WHERE generation=? AND session=?",
                (g.generation, session),
            ).fetchone() != (expected,):
                raise ValueError("conflicting witnessed input")
        archive.generation(g)
        stored = AppendOnly(archive.reader).put(context, raw)
        with closing(archive.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self.check_authority() != g:
                raise ValueError("authority changed")
            if (
                db.execute(
                    """UPDATE expectations SET state='verified'
                WHERE generation=? AND session=? AND digest=?""",
                    (g.generation, session, stored),
                ).rowcount
                != 1
            ):
                raise ValueError("unwitnessed input")
        proof, _ = archive.read_capture(session)
        if proof.digest != stored:
            raise ValueError("obsolete generation")
        with (
            closing(
                sqlite3.connect(self.service.resolve().as_uri() + "?mode=rw", uri=True)
            ) as db,
            db,
        ):
            db.execute(
                """UPDATE capture_protection SET state='verified',generation=?,verified_ns=?
                WHERE session_id=? AND manifest=? AND (state!='verified' OR generation!=?)""",
                (g.generation, time.time_ns(), session, manifest, g.generation),
            )
        return proof

    def permit(self, proof: Receipt, requests: Requests) -> None:
        g = self.check_authority()
        if (
            g.review
            or not g.allow_reclaim
            or time.time_ns() + g.minimum_remaining_ns >= g.retain_until_ns
        ):
            raise ValueError("independent reclaim permission missing")
        current, stored = self.archive.read_capture(proof.session)
        if current != proof or stored != requests or proof.generation != g.generation:
            raise ValueError("stale or mismatched proof")
        self.archive.generation(g)
        tenant, device, epoch, manifest, key = self._identity(proof.session)
        if (
            _digest(_encode([tenant, device, epoch, key])) not in g.devices
            or manifest != proof.manifest
            or _history(self.service) != g.history
            or self.archive.grant() != g
        ):
            raise ValueError("no usable base for this device")
