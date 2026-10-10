"""Regenerate deterministic, presentation-grade Ingolstadt traffic demand.

The three demand periods model an urban build-up, peak, and recovery. Binomial
arrivals avoid artificial fixed headways while preserving seed reproducibility.
All vehicles enter on their best available lane at their desired speed.

Run: python qvet_demo/config/sumo_assets/build_routes.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent
REPO = ASSETS.parents[2]
PERIODS_SECONDS = (0.55, 0.32, 0.45)
END_SECONDS = 1200
BINOMIAL_TRIALS = 8
MIN_TRIP_DISTANCE_M = 120
MAX_TRIP_DISTANCE_M = 1800
SEED = 42


def _normalize_generated_xml(path: Path) -> None:
    """Remove machine paths and generator timestamps from committed fixtures."""

    text = path.read_text(encoding="utf-8")
    normalized = re.sub(r"\n?<!--.*?-->\n?", "\n", text, flags=re.DOTALL)
    path.write_text(normalized, encoding="utf-8", newline="\n")


def _sumo_home() -> Path:
    try:
        import sumo as sumo_pkg

        return Path(sumo_pkg.__file__).resolve().parent
    except ImportError:
        pass
    for candidate in (
        Path(sys.prefix) / "Lib" / "site-packages" / "sumo",
        Path(sys.prefix) / "lib" / "site-packages" / "sumo",
    ):
        if (candidate / "tools" / "randomTrips.py").exists():
            return candidate
    raise SystemExit("SUMO not found  -  pip install eclipse-sumo")


def main() -> None:
    sumo_home = _sumo_home()
    trips = ASSETS / "_ig.trips.xml"
    routes = ASSETS / "city_ingolstadt.rou.xml"
    cmd = [
        sys.executable,
        str(sumo_home / "tools" / "randomTrips.py"),
        "-n",
        str(ASSETS / "city_ingolstadt.net.xml"),
        "-a",
        str(ASSETS / "vtypes.add.xml"),
        "-o",
        str(trips),
        "-r",
        str(routes),
        "--trip-attributes",
        'type="cars" departLane="best" departSpeed="max"',
        "--fringe-factor",
        "4",
        "--allow-fringe",
        "--length",
        "--lanes",
        "--speed-exponent",
        "1.0",
        "--random-factor",
        "1.3",
        "--min-distance",
        str(MIN_TRIP_DISTANCE_M),
        "--max-distance",
        str(MAX_TRIP_DISTANCE_M),
        "--remove-loops",
        "--end",
        str(END_SECONDS),
        "--period",
        *(str(period) for period in PERIODS_SECONDS),
        "--binomial",
        str(BINOMIAL_TRIALS),
        "--seed",
        str(SEED),
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, cwd=str(REPO), check=True)
    _normalize_generated_xml(trips)
    _normalize_generated_xml(routes)
    count = routes.read_text(encoding="utf-8").count("<vehicle ")
    print(
        f"wrote {routes} ({count} vehicles, periods={PERIODS_SECONDS}, "
        f"end={END_SECONDS}s)"
    )


if __name__ == "__main__":
    main()
