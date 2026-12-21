"""Local stopped-writer generations with independently retained trust records."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from uuid import uuid4

from qvet_autonomy.api.recovery import (
    DATABASES,
    authority,
    restore,
    settings_at,
    snapshot,
    verify,
)


def command(
    action: str, service: Path, sink: Path, trust: Path, generation: str | None = None
) -> dict[str, object]:
    service, sink, trust = (p.resolve() for p in (service, sink, trust))
    roots = (service, sink, trust)
    if any(
        a.is_relative_to(b)
        for i, a in enumerate(roots)
        for j, b in enumerate(roots)
        if i != j
    ):
        raise ValueError("separate service, sink and trust directories required")
    if action in ("dry-run", "backup"):
        if not all((service / name).is_file() for name in DATABASES):
            raise ValueError("incomplete service")
        if (service / "running").exists():
            raise RuntimeError("drain the service first")
        if action == "dry-run":
            return {"ready": True}
    if action == "backup":
        sink.mkdir(mode=0o700, exist_ok=True)
        trust.mkdir(mode=0o700, exist_ok=True)
        lock = trust / "backup.lock"
        with lock.open("x"):
            pass
        try:
            generation = uuid4().hex
            saved = snapshot(settings_at(service), sink / generation)
            record = {
                "generation": generation,
                "pin": saved.sha256,
                "completed": time.time(),
            }
            (trust / (generation + ".json")).write_text(json.dumps(record))
            tmp = trust / (generation + ".tmp")
            tmp.write_text(generation)
            os.replace(tmp, trust / "latest")
            return record
        finally:
            lock.unlink()
    generation = generation or (trust / "latest").read_text()
    if len(generation) != 32 or any(c not in "0123456789abcdef" for c in generation):
        raise ValueError("invalid generation")
    record = json.loads((trust / (generation + ".json")).read_text())
    if generation != record["generation"]:
        raise ValueError("wrong generation")
    if action == "restore":
        controls = json.loads((trust / "current.json").read_text())
        if (
            not isinstance(controls["deleted"], list)
            or not all(isinstance(item, str) and item for item in controls["deleted"])
            or not isinstance(controls["authority"], str)
            or not re.fullmatch("[0-9a-f]{64}", controls["authority"])
        ):
            raise ValueError(
                "current external authority and deletion register required"
            )
        pin = controls["checkpoint"]
        if pin is not None and (
            not isinstance(pin, list)
            or len(pin) != 3
            or not isinstance(pin[0], str)
            or type(pin[1]) is not int
            or pin[1] < 1
            or not isinstance(pin[2], str)
            or not re.fullmatch("[0-9a-f]{64}", pin[2])
        ):
            raise ValueError("invalid checkpoint")
        restore(
            sink / generation,
            service,
            record["pin"],
            current_authority=controls["authority"],
            checkpoint=None if pin is None else (pin[0], pin[1], pin[2]),
            deleted_sessions=frozenset(controls["deleted"]),
        )
    elif action == "verify":
        verify(sink / generation, record["pin"])
    elif action != "age":
        raise ValueError("unknown action")
    return {
        "generation": generation,
        "action": action,
        "age_s": round(time.time() - record["completed"], 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("dry-run", "backup", "age", "verify", "restore", "authority")
    )
    for name in ("service", "sink", "trust"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--generation")
    args = parser.parse_args()
    if args.action == "authority":
        print(authority(args.service / DATABASES[0]))
        return
    print(json.dumps(command(**vars(args))))


if __name__ == "__main__":
    main()
