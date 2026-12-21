"""Disposable two-process Autonomy profile. Start with a fresh ignored directory."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from multiprocessing import get_context
from pathlib import Path

from qvet_autonomy.api.capture_worker import CaptureWorker
from qvet_autonomy.api.recovery import authority, settings_at
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.world.landmark_revision import NS
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_backup import command
from scripts.pilot_monitor import observe, render
from scripts.pilot_recovery import api, enroll, stage, upload
from scripts.worldgraph_capture import OWNER, profile
from scripts.worldgraph_scene import PINS, START


def worker(service: Path) -> None:
    settings = settings_at(service)
    cal = profile("rig0")
    with (
        EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access,
        WorldGraphStore(settings.worldgraph_database_path) as world,
    ):
        consumer = CaptureWorker(
            access, world, calibrations={(OWNER, "rig0", "sha256:" + cal.sha256): cal}
        )
        while (service / "running").is_file():
            if not (service / "pause").exists():
                (service / "heartbeat").touch()
                if consumer.run_once() == "FAILED":
                    raise RuntimeError("fixture worker failed")
            time.sleep(0.1)


@contextmanager
def running(service: Path) -> Iterator[None]:
    marker = service / "running"
    marker.touch(exist_ok=False)
    child = get_context("spawn").Process(target=worker, args=(service,))
    try:
        child.start()
        start = time.monotonic()
        while (
            not (service / "heartbeat").exists()
            or (service / "heartbeat").stat().st_mtime < marker.stat().st_mtime
        ):
            if not child.is_alive() or time.monotonic() - start > 60:
                raise RuntimeError("worker unavailable")
            time.sleep(0.05)
        yield
    finally:
        marker.unlink()
        if child.pid is not None:
            child.join(30)
            if child.exitcode != 0:
                raise RuntimeError("worker did not stop cleanly")


def drill(root: Path) -> None:
    root = root.resolve()
    if not root.is_relative_to(Path(".tmp").resolve()) or root.exists():
        raise ValueError("new local directory required")
    root.mkdir(mode=0o700)
    service, sink, trust, receiver = (
        root / "service",
        root / "sink",
        root / "trust",
        root / "receiver.db",
    )
    settings = settings_at(service)
    device = enroll(settings, "rig0")
    with api(settings):
        pass
    command("dry-run", service, sink, trust)
    first = command("backup", service, sink, trust)
    (trust / "unresolved").write_text("0")

    def poll() -> dict[str, float]:
        values = observe(service, sink, trust, receiver, backup_limit=3600)
        (root / "metrics.prom").write_text(render(values))
        return values

    with api(settings) as client, running(service):
        (service / "pause").touch()
        spool = stage(root, device, "probe", int(time.time()) - START // NS - 90, PINS)
        upload(str(client.base_url), device, spool)
        accepted = time.monotonic()
        while True:
            data = poll()
            if min(data["oldest_seconds"], data["worker_age_seconds"]) > 1:
                break
            if time.monotonic() - accepted > 10:
                raise TimeoutError("stall not detected")
            time.sleep(0.1)
        detect = time.monotonic() - accepted
        poll()
        resumed = time.monotonic()
        (service / "pause").unlink()
        while poll()["publication_seconds_count"] != 1:
            if time.monotonic() - resumed > 30:
                raise TimeoutError("worker did not recover")
            time.sleep(0.1)
        clear = time.monotonic() - resumed
    # Corrupt only a disposable second generation. Keep the first intact.
    failed = command("backup", service, sink, trust)
    (sink / str(failed["generation"]) / "workflow.sqlite3").write_bytes(b"fixture")
    start = time.monotonic()
    poll()
    detected = time.monotonic() - start
    poll()
    command("backup", service, sink, trust)
    start = time.monotonic()
    poll()
    integrity_clear = time.monotonic() - start
    command("verify", service, sink, trust, str(first["generation"]))
    (trust / "current.json").write_text(
        json.dumps(
            {
                "authority": authority(settings.enterprise_database_path),
                "deleted": [],
                "checkpoint": None,
            }
        )
    )
    service.rename(root / "unavailable")
    service = root / "fresh"
    command("restore", service, sink, trust)
    with api(settings_at(service)) as client, running(service):
        client.get("/health/ready").raise_for_status()
        if poll()["publication_seconds_count"] != 1:
            raise ValueError("missing restored publication")
    with closing(sqlite3.connect(receiver)) as log:
        events = [
            dict(
                zip(
                    ("utc", "category", "status", "latency_ms", "reference"),
                    row,
                    strict=True,
                )
            )
            for row in log.execute("SELECT * FROM events ORDER BY rowid")
        ]
    for category in ("worker_stall", "integrity_failure"):
        if [e["status"] for e in events if e["category"] == category] != [
            "firing",
            "resolved",
        ]:
            raise ValueError("incorrect incident transitions")
    result = {
        "worker_detection_s": detect,
        "worker_clear_s": clear,
        "integrity_detection_s": detected,
        "integrity_clear_s": integrity_clear,
        "restored_publications": 1,
        "events": events,
    }
    (root / "events.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    drill(parser.parse_args().directory)


if __name__ == "__main__":
    main()
