"""Export and compare the served protocol without credentials or sample data."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from qvet_autonomy.api.recovery import settings_at
from scripts.pilot_recovery import api


def fingerprint(contract: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp, api(settings_at(Path(temp))) as client:
        contract = client.get("/openapi.json").raise_for_status().json()
    with args.destination.open("x", encoding="utf8") as out:
        json.dump(contract, out, indent=2, sort_keys=True)
    print(fingerprint(contract))


if __name__ == "__main__":
    main()
