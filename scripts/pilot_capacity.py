"""Open-loop signed upload and buyer-read drill. All durable state is disposable."""

from __future__ import annotations

import argparse
import json
import math
import platform
import sqlite3
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, closing
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import NamedTuple

from qvet_autonomy.api.app import ApiSettings
from qvet_autonomy.api.capture_worker import CaptureWorker
from qvet_autonomy.api.protection import Custody, Receipt, Requests
from qvet_autonomy.api.recovery import settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.spool import CaptureSpool
from qvet_autonomy.world.landmark_revision import NS
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_recovery import (
    Device,
    LostReply,
    api,
    enroll,
    process,
    reader,
    release,
    stage,
    upload,
)
from scripts.protected_capture import generation, provision
from scripts.protection_worker import serve
from scripts.worldgraph_capture import OWNER, digest, encode, profile, write_once
from scripts.worldgraph_delivery import ROUTE
from scripts.worldgraph_scene import PINS, START


class Scenario(NamedTuple):
    name: str
    seconds: int
    captures_s: int
    reads_s: int
    pause_s: float
    points: int = 0
    fresh: bool = False


CASES = (
    Scenario("quiet", 8, 1, 2, 0),
    Scenario("pilot", 10, 2, 5, 0),
    Scenario("burst", 5, 12, 12, 0),
    Scenario("stalled", 5, 2, 2, 2.25),
)
EXTENDED = (
    Scenario("fresh", 10, 2, 5, 0, 0, True),
    Scenario("soak", 40, 1, 2, 0),
    Scenario("small", 6, 2, 2, 0, 1),
    Scenario("large", 6, 2, 2, 0, 4),
)
ARTIFACT = f"/api/autonomy/v1/corridors/{ROUTE}/1/artifact"


@dataclass(frozen=True)
class Queue:
    ready: int
    processing: int
    oldest_s: float
    failed: int


def queue(db: sqlite3.Connection) -> Queue:
    """Use server receipt, not the device's historical observation timestamp."""
    rows = db.execute("""SELECT s.status, MAX(c.received_at_ns) FROM capture_sessions s
       JOIN capture_chunks c USING(session_id) WHERE s.status IN ('READY','PROCESSING','FAILED')
       GROUP BY s.session_id,s.status""").fetchall()
    ages = [(time.time_ns() - t) / 1e9 for status, t in rows if status != "FAILED"]
    states = [r[0] for r in rows]
    return Queue(
        states.count("READY"),
        states.count("PROCESSING"),
        max(ages, default=0.0),
        states.count("FAILED"),
    )


def pct(values: list[float], q: float) -> float:
    return sorted(values)[math.ceil(len(values) * q) - 1]


def run(
    out: Path,
    case: Scenario,
    epoch: int,
    protect: bool = False,
    independent: bool = False,
) -> dict[str, object]:
    with TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        settings = settings_at(root / "service")
        devices = [enroll(settings, f"rig{i}") for i in range(4)]
        headers = reader(settings, OWNER)
        consumer = reader(settings, OWNER) if case.fresh else headers
        count = case.seconds * case.captures_s
        offset = epoch - START // NS - 600
        first = stage(root, devices[0], "warm", offset, PINS)
        inputs = [
            stage(
                root,
                devices[i % 4],
                f"sample{i}",
                offset + 2 + i,
                PINS * (24 + i % 4)
                if case.name == "dense"
                else PINS[: case.points or (1, 1, 3, 4)[i % 4]],
                23 + i,
            )
            for i in range(count)
        ]
        sizes = [
            (
                p.with_suffix(".mcap").stat().st_size,
                (p.parent / p.stem / "chunk-000000.json").stat().st_size,
            )
            for p in inputs
        ]
        write_once(
            out / f"{case.name}-inputs.json",
            encode(
                {
                    "sizes_mcap_chunk": sizes,
                    "order": "four rigs round robin",
                    "seeds": [23 + i for i in range(count)],
                    "mcap": [
                        digest(p.with_suffix(".mcap").read_bytes()) for p in inputs
                    ],
                }
            ),
        )
        with api(settings) as client:
            origin = str(client.base_url)
            upload(origin, devices[0], first)
            process(settings, devices[0], first.with_suffix(".mcap"), time.time_ns())
            release(settings, "warm", 1, time.time_ns())
            expected = digest(
                client.get(ARTIFACT, headers=headers).raise_for_status().content
            )
        custody = None
        if protect:
            archive = provision(root)
            generation(settings, archive)
            custody = Custody(settings.enterprise_database_path, archive)
            custody.recover_pending(settings.capture_root, "warm")
        with api(settings) as service:
            return drive(
                out,
                case,
                settings,
                devices,
                inputs,
                str(service.base_url),
                headers,
                expected,
                consumer,
                custody,
                independent,
            )


def drive(
    out: Path,
    case: Scenario,
    settings: ApiSettings,
    devices: list[Device],
    inputs: list[Path],
    origin: str,
    headers: dict[str, str],
    expected: str,
    consumer: dict[str, str],
    custody: Custody | None,
    independent: bool = False,
) -> dict[str, object]:
    import httpx2 as httpx
    import psutil  # type: ignore[import-untyped]

    host = psutil.Process()
    work_done = Event()
    rotating = Event()
    events: list[dict[str, object]] = []
    publications: dict[str, float] = {}
    statuses: list[int] = []
    worker_errors: list[str] = []
    waits: list[int] = []
    verified: list[float] = []
    started = time.perf_counter()

    def elapsed() -> float:
        return time.perf_counter() - started

    class Timed(Custody):
        def protect(self, session: str, requests: Requests) -> Receipt:
            start = elapsed()
            proof = super().protect(session, requests)
            events.append(
                {
                    "type": "readback",
                    "index": int(session[6:]),
                    "start": start,
                    "done": elapsed(),
                }
            )
            return proof

        def permit(self, proof: Receipt, requests: Requests) -> None:
            start = elapsed()
            super().permit(proof, requests)
            events.append(
                {
                    "type": "permission",
                    "index": int(proof.session[6:]),
                    "start": start,
                    "done": elapsed(),
                }
            )

    if custody:
        custody = Timed(custody.service, custody.archive)

    def protect_one(i: int) -> None:
        if custody is None:
            return
        with CaptureSpool(inputs[i], byte_limit=32 * 1024**2) as spool:
            begin = elapsed()
            freed = spool.protect(
                inputs[i].stem, custody, reclaim=True, existing=independent
            )
            if freed <= 0 or spool.stats().retained_bytes:
                raise ValueError("unsafe capacity result")
        events.append(
            {
                "type": "protected",
                "index": i,
                "start": begin,
                "done": elapsed(),
                "bytes": freed,
            }
        )

    def send(i: int, due: float) -> None:
        begin = elapsed()
        device = devices[i % 4]
        retries = 0
        try:
            if i % 5 == 0:
                try:
                    upload(origin, device, inputs[i], True)
                except LostReply:
                    retries += 1
            upload(origin, device, inputs[i])
            events.append(
                {
                    "type": "upload",
                    "index": i,
                    "due": due,
                    "start": begin,
                    "done": elapsed(),
                    "retries": retries,
                }
            )
            if custody is not None and not independent:
                if (
                    case.name == "outage"
                    and not (custody.archive.reader.objects / "identity").is_file()
                ):
                    try:
                        protect_one(i)
                    except (ValueError, OSError):
                        events.append(
                            {"type": "deferred", "index": i, "done": elapsed()}
                        )
                    else:
                        raise ValueError("failed to isolate sink")
                else:
                    protect_one(i)
        except OSError as error:
            events.append(
                {
                    "type": "upload_error",
                    "index": i,
                    "done": elapsed(),
                    "class": type(error).__name__,
                    "retries": retries,
                }
            )

    def read(i: int, due: float) -> None:
        begin = elapsed()
        try:
            response = reader_client.get(ARTIFACT, headers=headers)
            status = response.status_code
            if status == 200 and digest(response.content) != expected:
                raise ValueError("immutable historical delivery changed")
        except httpx.HTTPError:
            status = 0
        statuses.append(status)
        events.append(
            {
                "type": "read",
                "index": i,
                "due": due,
                "start": begin,
                "done": elapsed(),
                "status": status,
            }
        )

    def work() -> None:
        with (
            EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as access,
            WorldGraphStore(settings.worldgraph_database_path) as world,
        ):
            profiles = {
                (OWNER, d.name, "sha256:" + profile(d.name).sha256): profile(d.name)
                for d in devices
            }
            worker = CaptureWorker(access, world, calibrations=profiles)
            published = 1
            while elapsed() < case.seconds + 100:
                if rotating.is_set() or elapsed() < case.pause_s:
                    time.sleep(0.02)
                    continue
                try:
                    start_work = elapsed()
                    result = worker.run_once()
                    tile_done = elapsed()
                    waits.append(access.last_claim_begin_ns)
                except sqlite3.OperationalError as exc:
                    worker_errors.append(exc.sqlite_errorname)
                    break
                if result is None:
                    if work_done.is_set():
                        return
                    time.sleep(0.01)
                    continue
                if result != "PUBLISHED":
                    worker_errors.append(result)
                    break
                published += 1
                # Get the new session from the worker's committed tile lineage.
                tile = world.latest(
                    str(access.capture_session(OWNER, "warm").published_tile_id)
                )
                added = set(tile.input_session_ids) - publications.keys() - {"warm"}
                if len(added) != 1:
                    raise ValueError("unexpected worker publication")
                name = added.pop()
                publish_started = elapsed()
                release(settings, name, published, time.time_ns())
                publications[name] = elapsed()
                events.append(
                    {
                        "type": "release",
                        "index": int(name[6:]),
                        "done": publications[name],
                        "worker_start": start_work,
                        "tile_done": tile_done,
                        "release_start": publish_started,
                        "claim_begin_ns": waits[-1],
                    }
                )
                if case.fresh:
                    base = f"/api/autonomy/v1/corridors/{ROUTE}/{published}"
                    wanted = (
                        fresh_client.get(base, headers=consumer)
                        .raise_for_status()
                        .json()["artifact_sha256"]
                    )
                    got = fresh_client.get(
                        base + "/artifact", headers=consumer
                    ).raise_for_status()
                    if digest(got.content) != wanted:
                        raise ValueError("new version mismatch")
                    done = elapsed()
                    verified.append(1000 * (done - publications[name]))
                    events.append(
                        {
                            "type": "verified",
                            "index": int(name[6:]),
                            "done": done,
                            "version": published,
                        }
                    )
            if not worker_errors:
                worker_errors.append("drain_timeout")

    samples = []
    alerts = []
    firing = False
    schedule = sorted(
        [(i / case.captures_s, "upload", i) for i in range(len(inputs))]
        + [(i / case.reads_s, "read", i) for i in range(case.reads_s * case.seconds)]
    )
    with ExitStack() as stack:
        reader_client = stack.enter_context(
            httpx.Client(base_url=origin, timeout=15, trust_env=False)
        )
        fresh_client = stack.enter_context(
            httpx.Client(base_url=origin, timeout=15, trust_env=False)
        )
        monitor = stack.enter_context(
            closing(
                sqlite3.connect(
                    settings.enterprise_database_path.as_uri() + "?mode=ro", uri=True
                )
            )
        )
        writers = [stack.enter_context(ThreadPoolExecutor(1)) for _ in devices]
        readers = stack.enter_context(ThreadPoolExecutor(4))
        runner = stack.enter_context(ThreadPoolExecutor(1))
        cpu = time.process_time()
        io = host.io_counters()
        before = 0
        storage = out
        outage = case.name == "outage" and custody is not None
        if custody is not None:
            storage = custody.archive.reader.objects
            before = sum(p.stat().st_size for p in storage.iterdir())
            if outage:
                (storage / "identity").rename(storage / "offline")
        stop = Event()
        cleaned: set[int] = set()
        if independent and custody:
            agent = stack.enter_context(ThreadPoolExecutor(1))
            maintenance = stack.enter_context(ThreadPoolExecutor(1))
            stack.callback(stop.set)
        started = time.perf_counter()
        if independent and custody:
            protection = agent.submit(serve, custody, settings.capture_root, stop, 4)
        worker_task = runner.submit(work)
        pos = 0
        futures: list[Future[None]] = []
        next_sample = 0.0
        rotations = 0
        while True:
            now = elapsed()
            if (
                case.name == "rotation"
                and independent
                and custody
                and rotations < 2
                and now >= 8 * (rotations + 1)
                and all(f.done() for f in futures)
                and len(cleaned)
                == len(publications)
                == sum(e["type"] == "upload" for e in events)
            ):
                rotating.set()
                stop.set()
                protection.result(timeout=15)
                g = generation(settings, custody.archive)
                stop.clear()
                protection = agent.submit(
                    serve, custody, settings.capture_root, stop, 4
                )
                rotating.clear()
                rotations += 1
                events.append(
                    {
                        "type": "rotation",
                        "index": rotations,
                        "start": now,
                        "done": elapsed(),
                        "generation": g.generation,
                    }
                )
            while pos < len(schedule) and schedule[pos][0] <= now:
                due, kind, i = schedule[pos]
                futures.append(
                    writers[i % 4].submit(send, i, due)
                    if kind == "upload"
                    else readers.submit(read, i, due)
                )
                pos += 1
            if independent and custody:
                if protection.done():
                    protection.result()
                    raise RuntimeError("protection stopped")
                if now > case.seconds + 100:
                    raise TimeoutError("protection drain timeout")
                if now >= next_sample:
                    for (name,) in monitor.execute(
                        "SELECT session_id FROM capture_protection WHERE state='verified' AND session_id!='warm'"
                    ):
                        idx = int(name[6:])
                        if idx not in cleaned:
                            cleaned.add(idx)
                            futures.append(maintenance.submit(protect_one, idx))
            if outage and now >= 7 and (independent or all(f.done() for f in futures)):
                (storage / "offline").rename(storage / "identity")
                outage = False
                for j in [
                    int(str(e["index"])) for e in events if e["type"] == "deferred"
                ]:
                    futures.append(writers[j % 4].submit(protect_one, j))
            if now >= next_sample:
                sample = queue(monitor)
                pending, oldest = monitor.execute(
                    "SELECT count(*),min(accepted_ns) FROM capture_protection WHERE state='pending' AND session_id!='warm'"
                ).fetchone()
                samples.append(
                    {
                        "t": now,
                        "rss": host.memory_info().rss,
                        "pending": pending,
                        "pending_age": (time.time_ns() - oldest) / 1e9 if oldest else 0,
                        **asdict(sample),
                    }
                )
                # A short dip after a lease completes should not close the incident.
                if (sample.oldest_s >= (0.5 if firing else 1.0)) != firing:
                    firing = not firing
                    alerts.append(
                        {
                            "t": now,
                            "event": "queue_age",
                            "state": "firing" if firing else "cleared",
                        }
                    )
                next_sample = now + 0.1
            if now >= case.seconds and all(f.done() for f in futures):
                work_done.set()
                if worker_task.done() and (
                    not independent or len(cleaned) == len(inputs)
                ):
                    if independent and custody:
                        stop.set()
                        protection.result(timeout=20)
                    break
            time.sleep(0.005)
        for future in futures:
            future.result()
        worker_task.result()
        wall = elapsed()
        cpu_s = time.process_time() - cpu
        writes = host.io_counters().write_bytes - io.write_bytes
        if (
            digest(
                reader_client.get(ARTIFACT, headers=headers).raise_for_status().content
            )
            != expected
        ):
            raise ValueError("post-load history mismatch")
    if custody is not None:
        if case.name == "rotation" and independent and rotations != 2:
            raise ValueError("missing rotation")
        if (
            not rotations
            and len(set(custody.archive.pending()) - {"warm"}) != len(inputs)
        ) or sum(e["type"] == "protected" for e in events) != len(inputs):
            raise ValueError("protection backlog did not drain")
        events.append(
            {
                "type": "storage",
                "done": wall,
                "bytes": sum(p.stat().st_size for p in storage.iterdir()) - before,
            }
        )
    events.sort(key=lambda x: float(str(x["done"])))
    raw = {
        "events": events,
        "samples": samples,
        "alerts": alerts,
        "worker_errors": worker_errors,
    }
    write_once(out / f"{case.name}-raw.json", encode(raw))
    times = [
        (t - int(name[6:]) / case.captures_s) * 1000 for name, t in publications.items()
    ]
    reads = [
        1000 * (float(str(e["done"])) - float(str(e["due"])))
        for e in events
        if e["type"] == "read" and e["status"] == 200
    ]
    if not reads or not times:
        raise RuntimeError("no successful samples")
    if case.pause_s and (not alerts or alerts[-1]["state"] != "cleared"):
        raise RuntimeError("stall alert failed")
    return {
        "case": case.name,
        "duration_s": wall,
        "drain_s": max(0, max(publications.values()) - case.seconds),
        "offered": len(inputs),
        "published": len(times),
        "published_in_window": sum(t <= case.seconds for t in publications.values()),
        "achieved_s": len(times) / wall,
        "read_ok": len(reads),
        "read_n": len(statuses),
        "read_rate_s": len(reads) / wall,
        "publication_ms_p50": pct(times, 0.5),
        "publication_ms_p95": pct(times, 0.95),
        "read_ms_p95": pct(reads, 0.95),
        "retries": sum(int(str(e.get("retries", 0))) for e in events),
        "upload_errors": sum(e["type"] == "upload_error" for e in events),
        "worker_errors": worker_errors,
        "max_oldest_s": max(r["oldest_s"] for r in samples),
        "max_ready": max(r["ready"] for r in samples),
        "cpu_s": cpu_s,
        "peak_rss": max(r["rss"] for r in samples),
        "process_write_bytes": writes,
        "alerts": alerts,
        "history_verified": True,
        "verified_new": len(verified),
        "new_read_ms_p95": pct(verified, 0.95) if verified else None,
        "claim_begin_ms": sum(waits) / 1e6,
        "claim_calls": len(waits),
        "ready_by_cutoff": sum(
            e["type"] == "upload" and float(str(e["done"])) <= case.seconds
            for e in events
        ),
        "read_by_cutoff": sum(
            e["type"] == "read"
            and e["status"] == 200
            and float(str(e["done"])) <= case.seconds
            for e in events
        ),
        "new_by_cutoff": sum(
            e["type"] == "verified" and float(str(e["done"])) <= case.seconds
            for e in events
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--burst-only", action="store_true")
    parser.add_argument("--epoch", type=int, default=int(time.time()))
    parser.add_argument("--protect", action="store_true")
    parser.add_argument("--cycles", action="store_true")
    parser.add_argument("--independent", action="store_true")
    parser.add_argument("--payload", action="store_true")
    args = parser.parse_args()
    cases = (
        (CASES[2],) if args.burst_only else CASES + (EXTENDED if args.extended else ())
    )
    if args.cycles:
        if not args.protect:
            parser.error("cycles require --protect")
        cases = (
            EXTENDED[0],
            Scenario("outage", 22, 2, 5, 0, 0, True),
            Scenario("rotation", 30, 1, 2, 0),
        )
    if args.independent and not args.protect:
        parser.error("independent requires protection")
    if args.payload:
        cases = (Scenario("dense", 8, 1, 2, 0),)
    out = args.output.resolve()
    out.mkdir()
    import psutil

    plan = {
        "cases": [c._asdict() for c in cases],
        "epoch": args.epoch,
        "protect": args.protect,
        "independent": args.independent,
        "custody_source": digest(Path("qvet_autonomy/api/protection.py").read_bytes()),
        "queue_source": digest(Path("qvet_autonomy/collection/spool.py").read_bytes()),
        "workers": 1,
        "maintenance_threads": int(args.independent),
        "protection_threads": int(args.independent),
        "writer_threads": 4,
        "read_threads": 4,
        "fresh_reader": "separate synchronous manifest and artifact GETs after publication only for fresh case",
        "cpu": platform.processor(),
        "os": platform.platform(),
        "ram": psutil.virtual_memory().total,
        "logical_cpus": psutil.cpu_count(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "psutil": psutil.__version__,
        "queue_age_s": {"fire": 1.0, "clear_below": 0.5},
        "provisional": {"publication_p95_ms": 2000, "read_p95_ms": 500, "errors": 0},
        "traffic": "One warmup signed upload and read. Fixed spacing. Four rigs. Every fifth chunk loses acknowledgment. 1,1,3,4 targets. New release per capture. Pilot assumes 4 rigs each sending a small clip every 2 s and five 1 Hz readers. Burst six times uploads. All synthetic.",
        "source": digest(Path(__file__).read_bytes()),
    }
    write_once(out / "plan.json", encode(plan))
    summary = []
    for case in cases:
        row = run(out, case, args.epoch, args.protect, args.independent)
        summary.append(row)
        print(json.dumps(row), flush=True)
    write_once(out / "summary.json", encode(summary))


if __name__ == "__main__":
    main()
