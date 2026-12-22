"""Disposable storage setup and a bounded, observed recovery exercise."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from qvet_autonomy.api.app import ApiSettings
from qvet_autonomy.api.protection import (
    AppendOnly,
    Custody,
    Grant,
    Reader,
    RecoverySet,
    rotate,
)
from qvet_autonomy.api.recovery import settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.spool import CaptureSpool, http_transport
from qvet_autonomy.world.landmark_revision import NS, Visit
from scripts.pilot_recovery import Device, LostReply, api, process, stage, upload
from scripts.worldgraph_capture import OWNER, digest
from scripts.worldgraph_delivery import ROUTE
from scripts.worldgraph_scene import START
from scripts.worldgraph_score import initial


def provision(root: Path) -> RecoverySet:
    for name in ("storage", "trust", "keys"):
        (root / name).mkdir(mode=0o700)
    (root / "storage" / "identity").write_bytes(os.urandom(32))
    key = root / "keys" / "recovery"
    with key.open("xb") as stream:
        stream.write(AESGCM.generate_key(bit_length=256))
    return RecoverySet(Reader(root / "storage", key), root / "trust")


def generation(
    settings: ApiSettings,
    archive: RecoverySet,
    checkpoint: tuple[str, int, str] | None = None,
) -> Grant:
    now = time.time_ns()
    return rotate(
        settings,
        archive,
        checkpoint=checkpoint,
        retain_until_ns=now + 86400 * NS,
        valid_until_ns=now + 3600 * NS,
        minimum_remaining_ns=3600 * NS,
        allow_reclaim=True,
        deleted=frozenset(),
    )


def publications(settings: ApiSettings) -> dict[str, int]:
    with closing(
        sqlite3.connect(
            settings.enterprise_database_path.resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        return dict(
            db.execute(
                "SELECT session_id,published_tile_version FROM capture_sessions WHERE status='PUBLISHED'"
            )
        )


@contextmanager
def deny_originals(root: Path, folders: tuple[Path, ...]) -> Iterator[list[str]]:
    """Restrict disposable drill paths only. A fresh reader also tests denial."""
    if not folders or any(
        folder.resolve().parent != root.resolve()
        or folder.name not in ("device", "live", "replacement")
        or folder.is_symlink()
        for folder in folders
    ):
        raise ValueError("unexpected isolation scope")
    markers = [folder / "access-probe" for folder in folders]
    for marker in markers:
        if marker.is_file() and marker.read_bytes() == b"test":
            continue
        with marker.open("xb") as stream:
            stream.write(b"test")
    denied = []
    with ExitStack() as stack:
        for folder, marker in zip(folders, markers, strict=True):
            if os.name == "nt":
                sid = (
                    subprocess.check_output(
                        ["whoami.exe", "/user", "/fo", "csv", "/nh"], text=True
                    )
                    .strip()
                    .split(",")[-1]
                    .strip('"')
                )
                if not sid.startswith("S-1-"):
                    raise ValueError("cannot identify test principal")

                def change(path: Path, flag: str, rule: str) -> None:
                    subprocess.run(
                        ["icacls.exe", str(path), flag, rule],
                        check=True,
                        stdout=subprocess.DEVNULL,
                    )

                change(folder, "/deny", "*" + sid + ":(OI)(CI)(RD)")
                stack.callback(change, folder, "/remove:d", "*" + sid)
            elif getattr(os, "geteuid", lambda: 0)() != 0:
                previous = folder.stat().st_mode & 0o777
                folder.chmod(0)
                stack.callback(folder.chmod, previous)
            else:
                raise PermissionError("unprivileged recovery account required")
            probe = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-c",
                    "import sys\ntry: open(sys.argv[1],'rb').read()\nexcept PermissionError: sys.exit(73)",
                    str(marker),
                ],
                capture_output=True,
                check=False,
            )
            if probe.returncode != 73:
                raise ValueError("source root still readable")
            try:
                marker.read_bytes()
            except PermissionError:
                denied.append(folder.name)
            else:
                raise ValueError("recovery process retained read access")
        yield denied


@contextmanager
def supervised(live: ApiSettings, archive: RecoverySet) -> Iterator[None]:
    """Separate process with no source spool, uploader or HTTP credentials."""
    with TemporaryDirectory(dir=archive.trust) as private:
        stop = Path(private) / "stop"
        command = [
            sys.executable,
            "-B",
            "-m",
            "scripts.protection_worker",
            "serve",
            str(live.enterprise_database_path.parent),
            "--objects",
            str(archive.reader.objects),
            "--trust",
            str(archive.trust),
            "--key-file",
            str(archive.reader.key_file),
            "--stop-file",
            str(stop),
        ]
        with subprocess.Popen(command, stdout=subprocess.DEVNULL) as worker:
            try:
                yield
            finally:
                stop.touch()
                try:
                    status = worker.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    worker.terminate()
                    raise
                if status:
                    raise RuntimeError("protection worker failed")


def cutover(
    root: Path,
    live: ApiSettings,
    archive: RecoverySet,
    devices: list[Device],
    owner: dict[str, str],
    offset: int,
    checkpoint: tuple[str, int, str],
) -> tuple[ApiSettings, Visit, dict[str, object]]:
    folder = root / "device"
    i, t, points = initial()[-1]
    partial = stage(folder, devices[7], "partial", offset + 65, points)
    late = stage(folder, devices[i], "sample6", offset + t, points)
    with api(live) as client:
        try:
            upload(str(client.base_url), devices[7], partial, True)
        except LostReply:
            pass
        else:
            raise ValueError("partial upload returned")
    with EnterpriseStore(live.enterprise_database_path, live.capture_root) as db:
        token = db.issue_api_key(
            tenant_id=OWNER,
            role="CONTRIBUTOR",
            scopes=("captures:write", "captures:read"),
            label="recovery",
            device_id="rig6",
        ).token
    baseline = publications(live)
    if baseline != {f"sample{j}": j + 1 for j in range(6)}:
        raise ValueError("unexpected baseline")
    from scripts.protection_worker import health

    generation(live, archive, checkpoint)
    with supervised(live, archive):
        deadline = time.monotonic() + 35
        while health(live.enterprise_database_path)["pending"]:
            if time.monotonic() > deadline:
                raise TimeoutError("pre-cutover protection failed")
            time.sleep(0.2)
    start = time.perf_counter()
    head = generation(live, archive, checkpoint)
    pause = time.perf_counter() - start
    with api(live) as client:
        upload(str(client.base_url), devices[i], late)
        ack = time.perf_counter()
    custody = Custody(live.enterprise_database_path, archive)
    storage = archive.reader.objects
    (storage / "identity").rename(storage / "offline")
    with CaptureSpool(late, byte_limit=32 * 1024**2) as spool:
        retained = spool.stats().retained_bytes
    if archive.pending():
        raise ValueError("unexpected prior exposure")
    with supervised(live, archive):
        deadline = time.monotonic() + 30
        while health(custody.service)["state"] != "unavailable":
            if time.monotonic() > deadline:
                raise TimeoutError("outage not observed")
            time.sleep(0.15)
    offline = health(custody.service)
    negative = archive.pending()
    if negative != {"sample6": "pending"}:
        raise ValueError("missing witness")
    denied_roots = (root / "live", folder)
    with deny_originals(root, denied_roots) as offline_denied:
        for _ in range(2):
            try:
                archive.restore_to(root / "negative")
            except ValueError as exc:
                if str(exc) != "unresolved protection":
                    raise
            else:
                raise ValueError("false success")
    (storage / "offline").rename(storage / "identity")
    # The original MCAP is additional provenance for the separate buyer proof.
    # HTTP publication itself uses only the signed requests.
    with api(live) as client, supervised(live, archive):
        url = "/api/autonomy/v1/captures/sessions/sample6"
        headers = {"Authorization": "Bearer " + devices[i].token}
        manifest = (
            client.get(url, headers=headers)
            .raise_for_status()
            .json()["capture_manifest_sha256"]
        )
        deadline = time.monotonic() + 35
        while True:
            result = (
                client.get(url, headers=headers, params={"durability": manifest})
                .raise_for_status()
                .json()["durability"]
            )
            if result["state"] == "verified":
                break
            if time.monotonic() > deadline:
                raise TimeoutError("no protected receipt")
            time.sleep(0.3)
        again = (
            client.get(url, headers=headers, params={"durability": manifest})
            .raise_for_status()
            .json()["durability"]
        )
        proof, _ = archive.read_capture("sample6")
        if (
            again["receipt"] != proof.digest
            or result["receipt"] != proof.digest
            or proof.manifest != manifest
        ):
            raise ValueError("inconsistent protected receipt")
        restart = health(custody.service)
        result_receipt = result
    mcap = late.with_suffix(".mcap").read_bytes()
    provenance = AppendOnly(archive.reader).put(proof.digest.encode(), mcap)
    disk_before = late.stat().st_size
    with CaptureSpool(late, byte_limit=32 * 1024**2) as spool:
        freed = spool.protect("sample6", custody, reclaim=True, existing=True)
        if freed != retained or freed <= 0:
            raise ValueError("logical reclaim mismatch")
    lag = time.perf_counter() - ack
    with CaptureSpool(late, byte_limit=32 * 1024**2) as spool:
        if spool.stats().retained_bytes or spool.protection("sample6") != "reclaimed":
            raise ValueError("incomplete reclaim")
    start = time.perf_counter()
    with deny_originals(root, denied_roots):
        payload = json.dumps(
            {
                "token": token,
                "owner": owner,
                "provenance": provenance,
                "received": START + (offset + 80) * NS,
                "start": start,
            }
        )
        output = subprocess.check_output(
            [sys.executable, "-B", "-m", "scripts.protected_capture", str(root)],
            input=payload,
            text=True,
        )
        result = json.loads(output)
    visit = Visit.model_validate_json(json.dumps(result.pop("visit")))
    if (
        visit.mcap != digest(mcap)
        or result["published"] != {**baseline, "sample6": 7}
        or result["historical"] != checkpoint[2]
    ):
        raise ValueError("recovery mismatch")
    with closing(sqlite3.connect(archive.trust / "incidents.db")) as log:
        incidents = log.execute(
            "SELECT status,reference FROM events ORDER BY rowid"
        ).fetchall()
    if [r[0] for r in incidents] != ["firing", "resolved"] or incidents[0][
        1
    ] != incidents[1][1]:
        raise ValueError("incident mismatch")
    return (
        settings_at(root / "replacement"),
        visit,
        dict(
            **result,
            baseline=baseline,
            generation=head.generation,
            manifest=proof.manifest,
            mcap=visit.mcap,
            increment=proof.digest,
            offline_denied=offline_denied,
            worker_offline=offline,
            worker_restarted=restart,
            receipt_retry=again,
            receipt_first=result_receipt,
            unresolved=negative,
            unwitnessed="unknown",
            witness=archive.pending(),
            incidents=[r[0] for r in incidents],
            snapshot_pause_s=pause,
            protection_lag_s=lag,
            logical_freed=freed,
            disk_before=disk_before,
            disk_after=late.stat().st_size,
            encrypted_bytes={
                key: (storage / value).stat().st_size
                for key, value in (
                    ("snapshot", head.generation),
                    ("requests", proof.digest),
                    ("provenance", provenance),
                )
            },
        ),
    )


def recover(root: Path) -> None:
    request = json.load(sys.stdin)
    denied = []
    for name in ("live", "device"):
        try:
            (root / name / "access-probe").read_bytes()
        except PermissionError:
            denied.append(name)
        else:
            raise ValueError("accessible original")
    archive = RecoverySet(
        Reader(root / "storage", root / "keys" / "recovery"), root / "trust"
    )
    live = archive.restore_to(root / "replacement")
    restored = time.perf_counter() - request["start"]
    proof, _ = archive.read_capture("sample6")
    mcap = root / "replacement" / "sample6.mcap"
    with mcap.open("xb") as stream:
        stream.write(archive.reader.read(request["provenance"], proof.digest.encode()))
    for attempt in range(2):
        with api(live) as client:
            if not attempt:
                path = f"/api/autonomy/v1/corridors/{ROUTE}/1/artifact"
                historical = digest(
                    client.get(path, headers=request["owner"])
                    .raise_for_status()
                    .content
                )
                pin = archive.grant().checkpoint
                if not pin or historical != pin[2]:
                    raise ValueError("historical checkpoint mismatch")
                history = time.perf_counter() - request["start"]
            archive.replay(
                "sample6",
                http_transport(str(client.base_url).rstrip("/"), request["token"]),
            )
        if not attempt:
            with EnterpriseStore(
                live.enterprise_database_path, live.capture_root
            ) as db:
                lease = db.claim_capture(now_ns=time.time_ns(), lease_ns=1)
                if not lease or lease.session.session_id != "sample6":
                    raise ValueError("repair lease failed")
                lease_attempt = lease.attempt
    visit = process(live, proof.device, mcap, request["received"])
    with EnterpriseStore(live.enterprise_database_path, live.capture_root) as db:
        partial = db.capture_session(OWNER, "partial")
        if (
            partial.status != "OPEN"
            or partial.received_chunk_count != 1
            or db.claim_capture(now_ns=time.time_ns(), lease_ns=1)
        ):
            raise ValueError("invalid repair backlog")
    print(
        json.dumps(
            {
                "denied": denied,
                "visit": visit.model_dump(),
                "published": publications(live),
                "partial": {"partial": partial.status},
                "replays": attempt + 1,
                "lease": lease_attempt,
                "historical": historical,
                "restore_s": restored,
                "history_s": history,
                "catchup_s": time.perf_counter() - request["start"],
            }
        )
    )


if __name__ == "__main__":
    recover(Path(sys.argv[1]))
