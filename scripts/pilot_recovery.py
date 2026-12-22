"""Opt-in, disposable loopback recovery drill inside the existing local checkout harness."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import httpx2 as httpx
import uvicorn
from solders.keypair import Keypair

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.capture_worker import CaptureWorker
from qvet_autonomy.api.corridor_checkout import LocalCheckout
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.device_proof import enrollment_message
from qvet_autonomy.api.recovery import authority, restore, snapshot
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.field_capture import prepare_capture, queue_capture
from qvet_autonomy.collection.spool import CaptureSpool, http_transport
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.world.landmark_revision import NS, Echo, RevisionIndex, Visit
from qvet_autonomy.world.revisit_slot import choices, draft
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_repair import Accounting, loopback, replay
from scripts.worldgraph_capture import OWNER, digest, encode, profile, write_once
from scripts.worldgraph_delivery import ROUTE, Proof, checkpoint, files
from scripts.worldgraph_scene import START, Point, generate
from scripts.worldgraph_score import initial


@contextmanager
def api(
    settings: ApiSettings, checkout: LocalCheckout | None = None
) -> Iterator[httpx.Client]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings, checkout=checkout),
                access_log=False,
                log_level="error",
                proxy_headers=False,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            limit = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > limit:
                    raise RuntimeError("loopback startup failed")
                time.sleep(0.01)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{sock.getsockname()[1]}",
                trust_env=False,
                timeout=15,
            ) as client:
                client.get("/health/ready").raise_for_status()
                yield client
        finally:
            server.should_exit = True
            thread.join(15)
            if thread.is_alive():
                raise TimeoutError("HTTP writers did not drain")


@dataclass(frozen=True)
class Device:
    name: str
    key: Keypair
    token: str


def enroll(settings: ApiSettings, rig: str) -> Device:
    key = Keypair()
    pub = str(key.pubkey())
    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as db:
        db.create_tenant(OWNER, OWNER)
        db.register_device(OWNER, rig)
        sig = key.sign_message(enrollment_message(OWNER, rig, 1, pub))
        db.enroll_device_key(OWNER, rig, 1, pub, str(sig), source="fixture")
        token = db.issue_api_key(
            tenant_id=OWNER,
            role="CONTRIBUTOR",
            scopes=("captures:write", "captures:read"),
            label="fixture",
            device_id=rig,
        ).token
    return Device(rig, key, token)


def reader(settings: ApiSettings, tenant: str) -> dict[str, str]:
    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as db:
        db.create_tenant(tenant, tenant)
        token = db.issue_api_key(
            tenant_id=tenant, role="CUSTOMER", scopes=("world:read",), label="local"
        ).token
        return {"Authorization": f"Bearer {token}"}


def stage(
    folder: Path,
    device: Device,
    session: str,
    second: int,
    points: tuple[Point, ...],
    seed: int = 17,
) -> Path:
    path = folder / (session + ".mcap")
    generate(path, device.name, second, points, seed)
    package = folder / session
    m = prepare_capture(
        path,
        package,
        tenant=OWNER,
        device=device.name,
        epoch=1,
        boot=session,
        calibration_sha256=profile(device.name).sha256,
        clock_uncertainty_ns=100000,
    )
    spool = folder / (session + ".db")
    with CaptureSpool(spool, byte_limit=32 * 1024**2) as queue:
        if not queue_capture(
            package,
            queue,
            str(device.key.pubkey()),
            str(device.key.sign_message(m.signing_bytes())),
        ):
            raise RuntimeError("spool admission failed")
    return spool


class LostReply(OSError):
    pass


def upload(origin: str, device: Device, path: Path, drop: bool = False) -> None:
    send = http_transport(loopback(origin), device.token)

    def relay(method: str, route: str, data: bytes) -> str:
        session = send(method, route, data)
        if drop and method == "PUT":
            raise LostReply("lost durable chunk response")
        return session

    with CaptureSpool(path, byte_limit=32 * 1024**2) as queue:
        if queue.upload_one(relay) != path.stem:
            raise RuntimeError("missing upload receipt")


def process(
    settings: ApiSettings, device: Device | str, path: Path, received: int
) -> Visit:
    rig = device if isinstance(device, str) else device.name
    cal = profile(rig)
    with (
        EnterpriseStore(settings.enterprise_database_path, settings.capture_root) as db,
        WorldGraphStore(settings.worldgraph_database_path) as world,
    ):
        session = db.capture_session(OWNER, path.stem)
        worker = CaptureWorker(
            db, world, calibrations={(OWNER, rig, session.sensor_config_hash): cal}
        )
        if worker.run_once() != "PUBLISHED":
            raise RuntimeError(
                f"worker rejected capture: {db.capture_processing_error(OWNER, path.stem)}"
            )
        item = db.get_capture_dataset(OWNER, path.stem)
        if (
            not item
            or not isinstance(item["data"], dict)
            or not db.capture_attestation(OWNER, path.stem)
        ):
            raise ValueError("worker evidence missing")
        data = item["data"]
        frames = [
            json.loads(encode(e.payload["radar_frame"]))
            for e in SessionReader(path).iter_events()
            if e.topic == "/qvet/radar"
        ]
        return Visit(
            session=path.stem,
            rig=rig,
            acquisition=digest(
                encode([(f["sensor_time_ns"], f["points"]) for f in frames])
            ),
            mcap=digest(path.read_bytes()),
            dataset=str(item["data_sha256"]),
            calibration=cal.sha256,
            chunks=tuple(data["input_chunk_sha256"]),
            origin=tuple(data["origin_wgs84"]),
            start_ns=int(data["observation_from_ns"]),
            end_ns=int(data["observation_to_ns"]),
            received_ns=received,
            echoes=tuple(
                Echo(
                    feature=f["feature_id"],
                    xyz=tuple(f["geometry_xyz_m"][0]),
                    last_ns=int(f["last_seen_ns"]),
                    scans=f["observation_count"],
                )
                for f in data["features"]
            ),
        )


def release(settings: ApiSettings, session: str, v: int, now: int) -> None:
    with (
        EnterpriseStore(settings.enterprise_database_path, settings.capture_root) as db,
        WorldGraphStore(settings.worldgraph_database_path) as world,
    ):
        tile = world.latest(str(db.capture_session(OWNER, session).published_tile_id))
        spec = CorridorSpec(
            ROUTE,
            v,
            OWNER,
            "private",
            "fixture",
            "signed simulation",
            ((tile.tile_id, tile.version),),
        )
        publish_corridor(db, world, spec, now_ns=now)


def receive(
    root: Path,
    client: httpx.Client,
    headers: dict[str, str],
    visits: tuple[Visit, ...],
    v: int,
    now: int,
) -> bytes:
    exchange = root / "exchange"
    exchange.mkdir(exist_ok=True)
    if v == 1:
        index = RevisionIndex(visits[0])
        arrivals = visits
        prior = None
    else:
        previous = files(root / "buyer", 1)[2].read_bytes()
        saved = Proof.model_validate_json(previous)
        index = RevisionIndex.resume(saved.arrivals, saved.answers, now - 12 * NS)
        arrivals = visits[-1:]
        prior = checkpoint(previous)
    answers = index.update(visits[1:] if v == 1 else arrivals, now)
    plan = None
    if v == 2:
        offers, plans = choices(index.base, answers, now, 17)
        slot = plans["directed"]
        mission = draft(index.base, slot, now, answers[slot.pin].event)
        plan = digest(encode((offers, plans, mission.to_dict())))
    route = f"/api/autonomy/v1/corridors/{ROUTE}/{v}"
    manifest = client.get(route, headers=headers).raise_for_status().content
    artifact = (
        client.get(route + "/artifact", headers=headers).raise_for_status().content
    )
    proof = Proof(
        version=v,
        previous=prior,
        manifest=digest(manifest),
        arrivals=arrivals,
        directed=None,
        mission_id=None,
        answers=answers,
        recomputed=index.recomputed,
        plan_sha256=plan,
    )
    raw = encode(proof.model_dump())
    for path, data in zip(files(exchange, v), (manifest, artifact, raw), strict=True):
        write_once(path, data)
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "scripts.worldgraph_delivery",
            "receive",
            str(exchange),
            str(v),
            "--buyer",
            str(root / "buyer"),
            "--trusted",
            digest(raw),
        ],
        check=True,
    )
    return artifact


def rehearse(
    root: Path,
    source: ApiSettings,
    checkout: LocalCheckout,
    resource: str,
    headers: dict[str, str],
    original: bytes,
    receipt: str,
) -> None:
    if (
        not root.resolve().is_relative_to(Path(".tmp").resolve())
        or checkout.sponsor is not None
    ):
        raise ValueError("local read-only drill required")
    out = root / "recovery"
    out.mkdir()
    with TemporaryDirectory(dir=root) as temp:
        private = Path(temp)
        seed = snapshot(source, private / "seed")
        live = restore(
            private / "seed",
            private / "live",
            seed.sha256,
            current_authority=authority(source.enterprise_database_path),
        )
        devices = [enroll(live, f"rig{i}") for i in range(8)]
        read = reader(live, OWNER)
        outsider = reader(live, "outside")
        offset = int(time.time()) - START // NS - 150
        epoch = START + offset * NS
        visits = []
        acknowledged: set[str] = set()
        with api(live, checkout) as c:
            origin = str(c.base_url)
            for i, t, pts in initial()[:-1]:
                spool = stage(private, devices[i], f"sample{i}", offset + t, pts)
                upload(origin, devices[i], spool)
                acknowledged.add(spool.stem)
                visits.append(
                    process(
                        live,
                        devices[i],
                        spool.with_suffix(".mcap"),
                        epoch + (t + 1) * NS,
                    )
                )
            release(live, visits[-1].session, 1, epoch + 70 * NS)
            first = receive(out, c, read, tuple(visits), 1, epoch + 70 * NS)
            i, t, pts = initial()[-1]
            late = stage(private, devices[i], "late", offset + t, pts)
            post = stage(private, devices[7], "aftercut", offset + 65, pts)
            with ThreadPoolExecutor(2) as pool:
                interrupted = pool.submit(upload, origin, devices[i], late, True)
                # Read only headers then discard the body. No buyer delivery acknowledgement.
                with c.stream("GET", resource, headers=headers) as response:
                    if (
                        response.status_code != 200
                        or response.headers["PAYMENT-RESPONSE"] != receipt
                    ):
                        raise ValueError("missing finalized entitlement")
                try:
                    interrupted.result()
                except LostReply:
                    pass
                else:
                    raise ValueError("interruption did not fire")
            ack = (
                c.get(
                    "/api/autonomy/v1/captures/sessions/late",
                    headers={"Authorization": "Bearer " + devices[i].token},
                )
                .raise_for_status()
                .json()
            )
            if ack["status"] != "OPEN" or ack["received_chunk_count"] != 1:
                raise ValueError("missing durable interrupted chunk")
            cutoff = time.perf_counter()
        backup = snapshot(live, private / "backup")
        write_once(
            out / "backup-manifest.json",
            (private / "backup" / "manifest.json").read_bytes(),
        )
        with api(live, checkout) as c:
            pause = time.perf_counter() - cutoff
            upload(str(c.base_url), devices[7], post)
            acknowledged.add(post.stem)
            ack_after = time.perf_counter() - cutoff
            write_once(private / "acknowledged.json", encode(sorted(acknowledged)))
        current = authority(live.enterprise_database_path)
        (private / "live").rename(private / "unavailable")
        start = time.perf_counter()
        wrong = private / "backup" / "workflow.sqlite3"
        saved_bytes = wrong.read_bytes()
        wrong.write_bytes((private / "backup" / "worldgraph.sqlite3").read_bytes())
        try:
            restore(private / "backup", private / "bad", backup.sha256)
        except ValueError as error:
            if "component mismatch" not in str(error):
                raise
        else:
            raise ValueError("accepted mixed snapshot")
        wrong.write_bytes(saved_bytes)
        restored = restore(
            private / "backup",
            private / "fresh",
            backup.sha256,
            current_authority=current,
            checkpoint=(ROUTE, 1, digest(first)),
        )
        with CorridorStore(restored.enterprise_database_path) as db:
            reconciliation = checkout.reconcile_batch(db, now=int(time.time()))
        with api(restored, checkout) as c:
            delivery = c.get(resource, headers=headers).raise_for_status()
            denied = c.get(resource, headers=outsider).status_code
            historical = (
                c.get(f"/api/autonomy/v1/corridors/{ROUTE}/1/artifact", headers=read)
                .raise_for_status()
                .content
            )
            if (
                delivery.content != original
                or delivery.headers["PAYMENT-RESPONSE"] != receipt
                or denied != 404
                or historical != first
            ):
                raise ValueError("restored buyer verification failed")
            recovery = time.perf_counter() - start
            contract = c.get("/openapi.json").raise_for_status().json()
            write_once(out / "openapi.json", encode(contract))
            challenge = c.post(
                "/api/autonomy/v1/corridors/local-validator-corridor/2/purchase",
                headers=outsider,
                json={"payer": str(Keypair().pubkey())},
            )
            if (
                challenge.status_code != 402
                or "PAYMENT-REQUIRED" not in challenge.headers
            ):
                raise ValueError("missing challenge")
            statuses = {
                "offer": challenge.status_code,
                "paid": delivery.status_code,
                "other_tenant": denied,
                "no_credentials": c.get(resource).status_code,
                "incorrect_scope": c.get(
                    resource, headers={"Authorization": "Bearer " + devices[6].token}
                ).status_code,
                "missing_body": c.post(
                    "/api/autonomy/v1/captures/sessions",
                    headers={"Authorization": "Bearer " + devices[6].token},
                    json={},
                ).status_code,
            }
            if tuple(statuses.values()) != (402, 200, 404, 401, 403, 422):
                raise ValueError("unexpected HTTP contract")
            write_once(out / "responses.json", encode(statuses))
            missing = []
            for name in json.loads((private / "acknowledged.json").read_bytes()):
                device = (
                    devices[7]
                    if name == post.stem
                    else devices[int(name.removeprefix("sample"))]
                )
                status = c.get(
                    "/api/autonomy/v1/captures/sessions/" + name,
                    headers={"Authorization": "Bearer " + device.token},
                )
                if status.status_code == 404:
                    missing.append(name)
                elif status.raise_for_status().json()["status"] != "PUBLISHED":
                    raise ValueError("unexpected pre-cut acknowledgement state")
            total = len(acknowledged)
            covered = total - len(missing)
            if missing != ["aftercut"]:
                raise ValueError("post-cut acknowledgement not identified")
            upload(str(c.base_url), devices[6], late)
            visits.append(
                process(
                    restored, devices[6], late.with_suffix(".mcap"), epoch + 80 * NS
                )
            )
            release(restored, "late", 2, epoch + 82 * NS)
            second = receive(out, c, read, tuple(visits), 2, epoch + 82 * NS)
            if (
                c.get(
                    f"/api/autonomy/v1/corridors/{ROUTE}/1/artifact", headers=read
                ).content
                != first
            ):
                raise ValueError("original release changed")
            # Negative control has neither server state nor a replayable device file.
            if (
                replay(
                    str(c.base_url), devices[7].token, private / "absent", "aftercut"
                )
                != "missing"
            ):
                raise ValueError("missing input must remain unresolved")
            if (
                replay(str(c.base_url), devices[6].token, post, "aftercut")
                != "quarantined"
            ):
                raise ValueError("wrong credential accepted")
            if (
                replay(str(c.base_url), devices[7].token, post, "aftercut")
                != "accepted"
            ):
                raise ValueError("replay failed")
        # Stop after durable acceptance. Restart and replay the identical requests.
        with api(restored, checkout) as c:
            if (
                replay(str(c.base_url), devices[7].token, post, "aftercut")
                != "accepted"
            ):
                raise ValueError("repeat replay failed")
            with EnterpriseStore(
                restored.enterprise_database_path, restored.capture_root
            ) as access:
                if access.claim_capture(now_ns=time.time_ns(), lease_ns=1) is None:
                    raise ValueError("missing repair lease")
            with (
                EnterpriseStore(
                    restored.enterprise_database_path, restored.capture_root
                ) as access,
                WorldGraphStore(restored.worldgraph_database_path) as world,
            ):
                rig = devices[7].name
                cal = profile(rig)
                worker = CaptureWorker(
                    access,
                    world,
                    calibrations={(OWNER, rig, "sha256:" + cal.sha256): cal},
                )
                if worker.run_once() != "PUBLISHED":
                    raise ValueError("repair publication failed")
                if (
                    access.claim_capture(now_ns=time.time_ns(), lease_ns=1) is not None
                    or access.capture_session(OWNER, post.stem).published_tile_version
                    != 8
                ):
                    raise ValueError("repair must publish exactly once")
            if (
                c.get(
                    f"/api/autonomy/v1/corridors/{ROUTE}/2/artifact", headers=read
                ).content
                != second
            ):
                raise ValueError("repair changed pinned version")
        result = {
            "snapshot": backup._asdict(),
            "drain_snapshot_restart_s": pause,
            "restore_to_verified_read_s": recovery,
            "through_revision_s": time.perf_counter() - start,
            "pre_cut_chunks_restored": ack["received_chunk_count"],
            "post_cut_manual": 0,
            "identified_after_cut": len(missing),
            "recovery_counts": asdict(Accounting(total, covered, 1, 0, 0)),
            "missing_control": asdict(Accounting(total, covered, 0, 0, 1)),
            "wrong_device_control": asdict(Accounting(total, covered, 0, 1, 0)),
            "replay_attempts": 2,
            "repaired_tile_version": 8,
            "post_cut_ack_s": ack_after,
            "mismatched_component": "rejected",
            "other_tenant": denied,
            "paid_sha256": digest(original),
            "receipt_sha256": digest(receipt.encode()),
            "r1_sha256": digest(first),
            "r2_sha256": digest(second),
            "reconciliation": reconciliation,
        }
        write_once(out / "results.json", encode(result))
